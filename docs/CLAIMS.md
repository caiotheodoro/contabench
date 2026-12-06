# Claim taxonomy and claims gate

**Status: infrastructure, in force for the documents listed in `data/claims/claims.json`
(`gated_documents`).** It does not gate `README.md`, which `tests/test_claims.py` covers.
The sources under `paper/` are gated documents and have a stricter gate of their own
(`docs/PAPER.md`). `DECISIONS.md` D031 and D084 record the choices.

## Taxonomy

Each claim has one class. The class fixes what must exist before the claim may be marked
`supported`.

| Class | What it asserts | Required before `supported` |
|---|---|---|
| `artifact` | a property of the code or data | a committed file, and a pointer into it when a value is quoted |
| `validation` | gold or engine correctness, within a stated scope | a committed receipt or test, and the scope |
| `construct` | what an instrument measures | a committed test of the instrument on scripted policies or generated items |
| `negative` | a floor, a null or a defect that is reported | the committed result |
| `limitation` | something the benchmark does not establish | the committed file that shows it |
| `pilot` | an observation on pilot runs | a committed summary; status is `pilot_only` at most, never `supported` |
| `confirmatory` | model behaviour on the frozen split | cannot leave `open` before a tagged freeze and a single scoring |
| `delta` | something not found in prior art | recorded zero-hit queries, own evidence, and a scope that says what was searched |
| `extension` | something that extends a named work | the work's key in `data/prior_art/registry.json` and own evidence |
| `retired` | a label the code does not support | the reason and the terms that may no longer be used |

Status is one of `supported`, `pilot_only`, `open` (names what it is blocked on) and `retired`.

## Rules the gate enforces

Implemented in `src/contabench/audit/claims_gate.py`, run by `tests/test_positioning.py` and
`make claims-gate`.

- **Register.** Every claim has a known class and status, a statement and a scope. Evidence
  entries resolve: the file exists, the JSON pointer resolves, and a stated `equals` holds.
  Prior-art keys exist in the registry. A delta's queries are recorded with zero hits.
- **References.** A claim reference in square brackets in a gated document resolves, and every registered
  claim is cited by at least one gated document.
- **Numbers.** A number in hand-written text must equal the rendered evidence of a claim cited
  on the same line. Identifiers, dates, statute numbers and text in backticks are not numbers.
  Generated blocks are exempt because they are rebuilt from the artifacts and checked for
  staleness.
- **Retired terms.** A retired claim's terms may appear only on a line that cites that claim.
- **Planted errors.** The tests plant a wrong number, an unregistered identifier, a venue name,
  an altered quote and a retired term, and require the gate to fail on each.

## What the gate does not establish

- It checks that a number matches its artifact. It does not check that the sentence around the
  number says what the artifact means.
- A delta rests on the recorded queries only. The gate cannot see work the queries missed.
- `extension` checks that the named work is registered, not that the description of it is fair;
  that needs a full-text reading.
- `README.md`, `CONTRACTS.md`, `PRE-REGISTRATION.md` and source docstrings still use terms
  retired here ([C-RET-BITEMPORAL], [C-RET-NEWSVENDOR], [C-RET-CATALA-LINEAGE]). Renaming them is
  an operator decision and is not made by this file.

## The gate on the paper

`paper/` exists as a scaffold (`docs/PAPER.md`, `DECISIONS.md` D084). Every source under it is
in `gated_documents`. Each generated file is a single generated block rebuilt from the artifacts by
`scripts/paper.py`, and `tests/test_paper.py` compares it with the tree. A hand-written source
carries no number at all: a value is printed by a macro bound to a `supported` claim
[C-FLOORS], and the withdrawn pilot [C-PILOT-WITHDRAWN] and the missing tag [C-NOT-FROZEN]
are stated in a block the scaffold must include. The registered hypotheses each have a
`confirmatory` claim, `open` until the tag exists and the held-out split is scored
[C-HYP-H1], [C-HYP-H2], [C-HYP-H3], [C-HYP-H4], [C-HYP-H5]; the suspended hypothesis has
its own [C-HYP-H6]. A claim that changes class or status after the freeze is a dated
`DECISIONS.md` entry.

## Planted wrong numbers

`scripts/claims_mutation.py` (`make claims-mutation`) changes the last digit of every value a
registered claim renders, of every number in the hand-written text of the gated documents and
of every number in `README.md`, one at a time, and records which changes a gate catches
[C-GATE-PLANTED]. A survivor in the first two scopes fails `make test`. The README scope is a
measurement: most of its numbers are read by no gate, and the report says how many. A source
under `paper/` must be listed in `gated_documents` and may not carry a number in a code span,
because the gate does not read code spans. `docs/EVIDENCE_MATRIX.md` tabulates what each claim
rests on.

## Register

Values in the evidence column are read from the artifacts when the block is rendered
(`scripts/check_claims.py --write`).

<!-- BEGIN GENERATED: claim-register -->
| Claim | Class | Status | Statement | Scope | Evidence (value read from the artifact) | Blocked on |
|---|---|---|---|---|---|---|
| C-RFB-AGREE | validation | supported | The engine's CBS, IBS and Imposto Seletivo arithmetic agrees with the pinned Receita Federal calculator on every compared vector of the live differential fuzz. | CBS, IBS and Imposto Seletivo fields only; the vectors the calculator accepted; one pinned calculator commit. | `data/manifests/rfb_diff_fuzz_receipt.json` `/n_vectors` = 10000; `data/manifests/rfb_diff_fuzz_receipt.json` `/n_compared` = 9897; `data/manifests/rfb_diff_fuzz_receipt.json` `/discrepancies` = 0; `data/manifests/rfb_diff_fuzz_receipt.json` `/passed` = True; `tests/test_rfb_receipt.py` | nothing |
| C-RFB-NEGCTRL | validation | supported | A planted rounding change in the engine is detected by the same comparison. | One mutation; it shows the comparison can fail, not how sensitive it is. | `data/manifests/rfb_diff_fuzz_receipt.json` `/negative_control/discrepancies` = 11; `data/manifests/rfb_diff_fuzz_receipt.json` `/negative_control/n_compared` = 986 | nothing |
| C-GOLD-COVERAGE | limitation | supported | Outside CBS, IBS and Imposto Seletivo arithmetic no authority calculator checks the gold, and the review pack carries no reviewer marks. | Legacy taxes, Simples Nacional, ISS, fiscal coding, credit rules. | `data/manifests/rfb_diff_fuzz_receipt.json` `/not_covered/0` = legacy ICMS/ISS/PIS/COFINS/IPI; `data/manifests/review_pack/manifest.json` `/what_this_is` = Design of the blinded professional review of the gold. It holds no reviewer answer; none exists.; `ISSUES.md` | nothing |
| C-GOLD-REVIEW | validation | open | Gold error under independent professional review is at or below a bound registered in advance. | Every scored field of every family, two reviewers. | none | wave 3 gates; no reviewer engaged |
| C-TRAJECTORIES | construct | supported | The same transaction is evaluated at each date of a legislated phase-in, with matched controls whose law does not change. | Synthetic items from one template per family; the fact patterns the generator emits. | `MEASUREMENT_CARD.json` `/n_trajectories` = 62; `MEASUREMENT_CARD.json` `/n_items` = 910; `src/contabench/generators/suite.py`; `tests/test_determinism_and_leakage.py` | nothing |
| C-ENDPOINT-DIRECTIONAL | construct | open | The temporal endpoint is zero for every policy that ignores the date. | Scripted policies: oracle, stale-law, copy of the prompt data, sum of every listed tax, anticipation. | none | wave 1 scripted-policy test; no-go criterion NG2 |
| C-FLOORS | negative | supported | Deterministic floors are reported beside every result, including the floor that applies the earliest law at every date. | The development split only. | `MEASUREMENT_CARD.json` `/arms/stale_law/efl_bps_audit_strict` = 387.22; `MEASUREMENT_CARD.json` `/arms/stale_law/t7_slp_rate` = 0.75; `MEASUREMENT_CARD.json` `/split` = dev | nothing |
| C-PILOT-NO-STALE | pilot | open | Under the metric as registered, the pilot runs show no stale-law answer. | Three low-cost models, a fixed subset of two splits; not a result. | none | a pilot collected again: the 16 run summaries are withdrawn (DECISIONS.md D043) and no count is published; then wave 1 component-level decomposition writing its counts to a committed summary |
| C-PILOT-WITHDRAWN | negative | supported | The model-arm pilot is withdrawn: no run summary is in the tree, none was scored against the current gold, and answers are pending collection. | The pilot runs named in the withdrawal manifest; the answer rows are kept outside the results directory and are not a result. The classification-ruling runs are a separate measurement and are not withdrawn. | `data/manifests/pilot_withdrawal.json` `/status` = withdrawn; `data/manifests/pilot_withdrawal.json` `/decision` = D043; `data/manifests/pilot_withdrawal.json` `/withdrawn_on` = 2026-12-01; `data/manifests/pilot_withdrawal.json` `/reason/pending_answers/n_runs` = 16; `data/manifests/pilot_withdrawal.json` `/reason/mixed_gold/n_summaries_scored_against_current_gold` = 0; `data/manifests/pilot_pending_amendments.json` `/totals/n_pending` = 1040; `tests/test_pilot_withdrawal.py` | nothing |
| C-NOT-FROZEN | limitation | supported | The pre-registration is an untagged draft and the tree is not ready for the tag; no result on the held-out split exists. | The freeze checklist as read from committed files; items marked manual are not machine-checked. | `data/manifests/freeze_readiness.json` `/ready_to_tag` = False; `data/manifests/freeze_readiness.json` `/tag` = prereg-v1; `data/manifests/freeze_readiness.json` `/by_stage/before_tag/fail` = 8; `tests/test_freeze_tools.py` | nothing |
| C-LEAK | limitation | supported | Splits share no decision content, and most test configurations also occur in the other splits. | One template per family; rendered prompts are near-duplicates by construction. | `data/manifests/leak_probe.json` `/decision_tuple_overlap` = 0; `data/manifests/leak_probe.json` `/structural_config_overlap_rate` = 0.6143; `data/manifests/leak_probe.json` `/rendered_minhash_max` = 0.9219 | nothing |
| C-NUMBER-CHANNEL | limitation | supported | The item number a prompt prints is a channel to the gold: a scripted arm that reads the number and no fact is above its number-blind control. The channel is priced on the public splits and is not closed. | Scripted arms on the development and calibration splits, each answered from the other's gold; no model was tested for using the number, so the arms are not an upper bound; the held-out split was not generated and the size of the channel there is unmeasured. | `results/number_only_floor.json` `/directions/0/target_split` = val_cal; `results/number_only_floor.json` `/directions/1/target_split` = dev; `results/number_only_floor.json` `/not_measured/test_frozen` = never generated here; the generator code is the same for every split, so the channel exists there by construction and its size is not measured; `tests/test_number_only_floor.py` | nothing |
| C-TEMPORAL-FINDING | confirmatory | open | Any statement about how models behave across the transition. | Decided by data that does not exist. | none | waves 2 to 5: frontier rehearsal, gold review, tagged freeze, confirmatory run; no-go criteria NG4, NG5, NG6 |
| C-HYP-H1 | confirmatory | open | The outcome of hypothesis H1 of the draft pre-registration, read by its own decision rule. | The held-out split, scored once after the tag. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H2 | confirmatory | open | The outcome of hypothesis H2 of the draft pre-registration, read by its own decision rule. | The held-out split, scored once after the tag. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H3 | confirmatory | open | The outcome of hypothesis H3 of the draft pre-registration, read by its own decision rule. | The held-out split, scored once after the tag. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H4 | confirmatory | open | The outcome of hypothesis H4 of the draft pre-registration, read by its own decision rule. | The held-out split, scored once after the tag. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H5 | confirmatory | open | The outcome of hypothesis H5 of the draft pre-registration, read by its own decision rule. | The held-out split, scored once after the tag. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H6 | confirmatory | open | The outcome of hypothesis H6 of the draft pre-registration, read by its own decision rule. | Suspended: the anchor set it needs is in no split. The hypothesis text is in PRE-REGISTRATION.md and is not restated here. | none | suspended and not testable as built (DECISIONS.md D006); then the tag prereg-v1 and a single scoring |
| C-GATE-PLANTED | validation | supported | A wrong number planted at any value a registered claim renders, or in the hand-written text of a gated document, fails the claims gate; most numbers in the README are read by no gate. | The last digit of each number moved by one. Gated documents and claim values only; the README is measured, not gated; numbers inside code spans and generated blocks are not read by the docs gate. The document evidence exposes how many positions exist; when that count is zero, zero survivors is vacuous as a document measurement. The mechanism is tested by planted unit cases, and generated paper bytes are held by the paper and staleness gates instead. | `data/manifests/claims_gate_mutation.json` `/claim_evidence/n_values` = 21; `data/manifests/claims_gate_mutation.json` `/claim_evidence/n_survivors` = 0; `data/manifests/claims_gate_mutation.json` `/gated_documents/n_numbers` = 0; `data/manifests/claims_gate_mutation.json` `/gated_documents/n_survivors` = 0; `data/manifests/claims_gate_mutation.json` `/readme/n_numbers` = 313; `data/manifests/claims_gate_mutation.json` `/readme/n_caught` = 275; `tests/test_claims_mutation.py` | nothing |
| C-OUTSIDE-RESCORE | validation | open | A party outside the project rebuilds every committed result from the committed raw rows on a clean export and gets the committed bytes. | The commit named in the report; replay uses the project's own scorer, so it shows the rows give the results, not that the scorer or the gold is right. | none | no party outside the project has run scripts/outside_rescore.py; a rehearsal by the project does not count |
| C-DELTA-AUTHORITY-GATE | delta | supported | Among the works registered here and the recorded queries, none gates benchmark gold on a differential test against a tax authority's own open-source calculator. | What was searched: the arXiv API with the recorded queries, and the abstracts of the registered works. Not searched: full texts, proceedings, repositories. | `data/manifests/rfb_diff_fuzz_receipt.json` `/rfb_repo` = ReceitaFederal/calculadora-rtc-regime-regular; prior art `arxiv:2011.07966`; prior art `arxiv:2507.16126`; prior art `arxiv:2610.02792`; zero-hit query `all:tax AND all:"differential testing"` | nothing |
| C-DELTA-BRAZIL-REFORM | delta | supported | The recorded arXiv queries return no work on Brazil's consumption-tax reform or Simples Nacional. | What was searched: the arXiv API with the recorded queries. Not searched: Portuguese-language venues, proceedings, repositories. | `data/statutes/corpus.json`; prior art `arxiv:2505.15916`; prior art `doi:10.1007/978-3-031-79029-4_32`; zero-hit query `all:"reforma tributária"`; zero-hit query `all:IBS AND all:CBS AND all:Brazil`; zero-hit query `all:"Simples Nacional"`; zero-hit query `all:Brazil AND all:tax AND all:"large language model"` | nothing |
| C-EXT-PRICED-LOSS | extension | supported | Scoring tax errors by statutory penalty, with a cost for deferring to a professional, extends an existing construction to several Brazilian profiles. | The profiles are modelling choices; no professional has signed their derivation. | `MEASUREMENT_CARD.json` `/profiles_defined/0` = audit_strict; `src/contabench/eval/loss.py`; prior art `arxiv:2508.21051` | nothing |
| C-EXT-TEMPORAL-TAXONOMY | extension | supported | The temporal error labels adapt published failure modes; the label for a false change on a matched control is the added cell. | Labels exist in code; no model result supports any of them. | `src/contabench/eval/loss.py`; prior art `arxiv:2605.23497`; prior art `arxiv:2608.09393`; prior art `arxiv:2608.14610`; prior art `arxiv:2611.03576` | nothing |
| C-EXT-EXECUTABLE-ORACLE | extension | supported | An executable statutory oracle with a rule trace per item follows an established line of work. | The trace is an ordered list of steps. | `src/contabench/rules/registry.py`; prior art `arxiv:2005.05257`; prior art `arxiv:2604.04443`; prior art `arxiv:2412.08972`; prior art `arxiv:2011.07966` | nothing |
| C-EXT-CLUSTER-CI | extension | supported | Cluster-aware intervals and the design effect apply published guidance on evaluation uncertainty. | Reported for floors on the development split. | `MEASUREMENT_CARD.json` `/arms/stale_law/deff` = 5.864; prior art `arxiv:2411.00640` | nothing |
| C-RET-BITEMPORAL | retired | retired | The engine is described by its valid-time axis only. | Positioning documents; README and CONTRACTS wording is the operator's decision. | none | no generator, prompt or test varies what was known when |
| C-RET-NEWSVENDOR | retired | retired | The loss is described as an asymmetric piecewise-linear loss. | Positioning documents. | none | no scoring, abstention or calibration path uses the quantile |
| C-RET-CATALA-LINEAGE | retired | retired | The rule registry is described as dated metadata records. | Positioning documents. | none | the registry implements no prioritised default logic |
| C-RET-FIRST-BRAZILIAN | retired | retired | Priority is claimed only as a delta with its search scope. | Positioning documents. | none | Brazilian tax question-answering work is registered here and one of its sources was not read |
| C-RET-CONTAMINATION-FREE | retired | retired | Items dated after the reform's enactment are described as enacted law not yet in force. | Positioning documents. | none | the reform was enacted before the pilot models were trained, so its text can be in training data |
<!-- END GENERATED: claim-register -->
