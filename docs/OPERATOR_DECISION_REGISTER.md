# Operator decision register

Every question the tree leaves to the operator across D148 to D152 and issues 16, 21, 22, 25,
31 and 32, in one place (`DECISIONS.md` D171). Each row is a question, not an answer: its
`decision` is `null`, the committed state that says so is named, and the check refuses the
tree when a row and the tree disagree. Nothing here decides, signs, recommends or authorizes
anything.

- Specification (hand-kept): `data/operator/decision_register.json`.
- Written from it: `data/manifests/operator_decision_register.json` and the block below
  (`make operator-decisions`; `make operator-decisions-check` compares and writes nothing;
  `make operator-decisions-status` prints one line per row).
- Held by `tests/test_operator_decisions.py`.

**How a row is decided.** The operator writes a dated entry of `DECISIONS.md` that records the
answer in the way the row names (a signing line of the closure matrix, the strict-parsing
signoff, the G-b renewal record, the authorization line, or an entry in words), and, in the
same change, sets the row's `decision` and `decided_by` to that entry. The check refuses a row
set decided with no entry, with an entry the file does not have, with an entry not after D171,
while nothing it names moved, or while a row it comes after is undecided; and a row left
undecided once a record it names has moved or a signing line stands on its gate. A session
never sets a row decided on its own.

**What prose may not say.** A sentence of a tracked Markdown or paper file that says the
operator or owner decided, signed, chose, approved or authorized something fails the check
unless it is listed under `prose_waivers` with a reason. The entries of that list are in the
generated block below, each with its reason.

<!-- BEGIN GENERATED: operator-decision-register -->
**37 questions, 37 undecided, 0 decided.** Nothing is refused on this tree.


### Professional review rules (D148, issue 1)

#### `review-q1`

- **Question:** Must each reviewer answer a smallest share of the items blind? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered: no share`, “A1 at a share and a scope the operator names (grid in `design.A1_by_share`)”
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **No closure gate:** D148 limit (5): only the fourth question bears on a gate of the closure spec; the other five have none, and this register does not add one
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/0/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.

#### `review-q2`

- **Question:** How many items may owe their clearance to the unblinded resolution? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered: no cap`, “A2 at a cap and a scope the operator names (grid in `design.A2_by_cap_on_the_random_part`)”, `A2 at zero on the random part: the registered bound is asked of the blind pass`
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **No closure gate:** D148 limit (5): only the fourth question bears on a gate of the closure spec; the other five have none, and this register does not add one
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/1/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.

#### `review-q3`

- **Question:** May an item be cleared when no blind answer agreed with the gold on it? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered`, `A3 with one reviewer`, `A3 with every reviewer: only an item opened by an objection on answers that all agree with the gold can then be cleared`
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **No closure gate:** D148 limit (5): only the fourth question bears on a gate of the closure spec; the other five have none, and this register does not add one
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/2/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.

#### `review-q4`

- **Question:** Who adjudicates? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered`, `B1: every reviewer is an adjudicator`, `B2: at least one adjudicator is no reviewer (excludes B3)`, `B3: only reviewers adjudicate (excludes B2)`
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **Closure gates:** `review-adjudicator` is open, stage `before_tag`, blocks `freeze:gold-review-bound`
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/3/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.

#### `review-q5`

- **Question:** What must a decision entry a verdict cites show? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered`, `C3: the entry carries each response file's SHA-256`, `C2: the entry names each item it resolves`, `C1: the entry's date is not before the latest date_completed`
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **No closure gate:** D148 limit (5): only the fourth question bears on a gate of the closure spec; the other five have none, and this register does not add one
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/4/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.

#### `review-q6`

- **Question:** Should `evidence_status` say how much of a passing report rests on the unblinded step? (issue 1; D148)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `leave as registered`, “the three candidate words of `candidate_evidence_status`, reported beside the registered word and gating nothing”
- **What says it is undecided:** `data/manifests/review_blind_minimum.json` `/decided` is `null`; `data/manifests/review_blind_minimum.json` `/review_status/stage` is `"designed_not_run"`
- **No closure gate:** D148 limit (5): only the fourth question bears on a gate of the closure spec; the other five have none, and this register does not add one
- **What an answer touches:** the rows of CONTRACTS.md section 10 the question names (`data/manifests/review_blind_minimum.json` `/questions/5/contract_rows`); registering a rule is an edit to the scorer before any answer, which moves the engine fingerprint (D148 limit 2) (`src/contabench/validators/review_score.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/REVIEW_BLIND_MINIMUM_PACKET.md`.


### Loss-profile coefficients (D149, issue 31)

#### `loss-risk-adjusted-c-under`

- **Question:** risk_adjusted c_under: the registered value or the product its citation names (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `registered`, `product`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/risk_adjusted_c_under` is `"registered"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-selic-interest`

- **Question:** The interest inside audit_strict_selic: the registered round figure or a window of the archived series (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `registered`, `latest_window`, `last_three_years_min`, `last_three_years_max`, `series_min`, `series_max`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/selic_interest` is `"registered"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-self-correction-charge`

- **Question:** What self_correction charges on an underpayment: the late-payment fine, the interest, or both (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `late_fine_only`, `interest_only_12m`, `interest_only_24m`, `interest_only_36m`, `interest_only_60m`, `fine_and_interest_12m`, `fine_and_interest_24m`, `fine_and_interest_36m`, `fine_and_interest_60m`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/self_correction_charge` is `"late_fine_only"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-c-over-friction`

- **Question:** The c_over of self_correction and risk_adjusted: the unsourced friction or the case in which the refund is never used (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `registered`, `right_never_used`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/c_over_friction` is `"registered"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-principal`

- **Question:** Whether the tax itself is counted inside c_under (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `counted`, `not_counted`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/principal` is `"counted"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-h5-lists-risk-adjusted`

- **Question:** Whether H5 lists the asymmetry of risk_adjusted (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `left_out`, `listed`
- **What says it is undecided:** `data/manifests/loss_profile_sensitivity.json` `/registered_scenario/h5_lists_risk_adjusted` is `"left_out"`; `data/manifests/loss_profile_decision_deepening.json` `/decides` is `[]`; `ISSUES.md` still says: "- **Open, each the operator's, each with what it moves in the document:**"
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the files, lines and figures adopting a level touches, and what taking it back means (`data/manifests/loss_profile_decision_deepening.json` `/adoption`); the citation strings and coefficients of the profiles (`src/contabench/eval/loss.py`); the profile table of the contract (`CONTRACTS.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.

#### `loss-h5-wording`

- **Question:** The wording of H5: the sign of tau, weak or strict monotonicity, which arms, the fee, the interval that makes a reversal significant (issue 31; D149)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `both_rungs_exclude_zero`, `adjacent_rungs_exclude_zero`, `change_excludes_zero`, `reversal_in_95_of_100_resamples`
- **What says it is undecided:** `ISSUES.md` still says: "It also lists three questions about the wording of H5"; `data/manifests/loss_profile_decision_deepening.json` `/recommends` is `[]`
- **Closure gates:** `issue-31-loss-profiles` is open, stage `before_tag`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the hypothesis text of the draft (`PRE-REGISTRATION.md`); the readings of H5 counted (`data/manifests/loss_profile_decision_deepening.json` `/significance_readings`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/LOSS_PROFILE_DECISION_DEEPENING.md`.


### Strict parsing (D150, issue 25)

#### `strict-amount-type`

- **Question:** may primary_tax_brl be a JSON number, and if it may, may the number carry an exponent (issue 25; D150)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `number_any`, `number_plain`, `string_only`
- **What says it is undecided:** `data/manifests/strict_json_signoff.json` `/choices/amount_type` is `null`; `data/manifests/strict_json_signoff.json` `/status` is `"unsigned"`
- **Closure gates:** `issue-25-amount-type` is open, stage `before_tag`, waits on `issue-25-strict-json-rehearsal`, blocks `action:tag`, `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** what the walk of each pair moved against the prediction (`data/manifests/strict_json_decision_evidence.json` `/prediction_against_walk`); the files holding a hash a parser change moves (`data/manifests/strict_json_policy_consequences.json`); a pair no scenario walked needs a scenario and a new rehearsal before it can be signed (`ISSUES.md`)
- **Recorded by:** a dated entry carrying the strict-parsing signing line, and data/manifests/strict_json_signoff.json filled in by its own tool (docs/STRICT_JSON_MIGRATION.md). Packet: `docs/STRICT_JSON_OPERATOR_PACKET.md`.

#### `strict-t1-real-envelope`

- **Question:** does T1-Real keep reading an object with text around it, or take the envelope of the arms' parser (issue 25; D150)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `first_to_last_brace`, `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object`
- **What says it is undecided:** `data/manifests/strict_json_signoff.json` `/choices/t1_real_envelope` is `null`; `data/manifests/strict_json_signoff.json` `/status` is `"unsigned"`
- **Closure gates:** `issue-25-t1real-envelope` is open, stage `before_tag`, waits on `issue-25-strict-json-rehearsal`, blocks `freeze:leak-evidence-current`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** what the walk of each pair moved against the prediction (`data/manifests/strict_json_decision_evidence.json` `/prediction_against_walk`); the files holding a hash a parser change moves (`data/manifests/strict_json_policy_consequences.json`); a pair no scenario walked needs a scenario and a new rehearsal before it can be signed (`ISSUES.md`)
- **Recorded by:** a dated entry carrying the strict-parsing signing line, and data/manifests/strict_json_signoff.json filled in by its own tool (docs/STRICT_JSON_MIGRATION.md). Packet: `docs/STRICT_JSON_OPERATOR_PACKET.md`.

#### `strict-flagged-token-rule`

- **Question:** What a flagged token report does to a run (issue 25; D150)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `ISSUES.md` still says: "a rule states what a flagged token report does to a run"
- **Closure gates:** `issue-25-flagged-token-rule` is open, stage `unstaged`
- **What an answer touches:** the closing condition of issue 25 (`ISSUES.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md).

#### `defects-adversarial-only-catch`

- **Question:** Whether a defect caught as a wrong result only by the adversarial tests is caught well enough (issue 25; D150)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `ISSUES.md` still says: "what to do with a test that fails on the neutral edit alone"
- **Closure gates:** `issue-25-adversarial-only-catch` is open, stage `unstaged`
- **What an answer touches:** the closing condition of issue 25 (`ISSUES.md`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md).


### Guard G-b renewal (D152, issue 22)

#### `gb-accesses-before-d058`

- **Question:** The choice `accesses_before_d058` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `accepted_as_recorded`, `split_declared_spent`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/accesses_before_d058` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **Closure gates:** `issue-22-prior-accesses` is open, stage `before_tag`, blocks `issue-22-probe-authorization`
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-seed`

- **Question:** The choice `seed` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `published_seed_kept`, `private_seed_committed`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/seed` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **Closure gates:** `freeze:seed-decision` is open, stage `before_tag`, blocks `action:tag`, `freeze:prereg-not-a-draft`, `freeze:seed-commitment`, `issue-22-probe-authorization`
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-generator-changes-before-the-tag`

- **Question:** The choice `generator_changes_before_the_tag` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `none_planned`, `planned_and_named`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/generator_changes_before_the_tag` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **No closure gate:** the choice is a field of the renewal record (D152) and has no gate of its own in the closure spec
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-if-the-probe-fails`

- **Question:** The choice `if_the_probe_fails` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `validate_stays_red_until_a_later_probe`, `repair_named_in_the_entry`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/if_the_probe_fails` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **Closure gates:** `issue-22-failed-probe-rule` is open, stage `before_tag`, blocks `issue-22-probe-authorization`
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-one-entry-one-probe`

- **Question:** The choice `one_entry_one_probe` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `kept`, `reversed_by_entry`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/one_entry_one_probe` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **No closure gate:** the choice is a field of the renewal record (D152) and has no gate of its own in the closure spec
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-commit-and-clean-tree-in-the-record`

- **Question:** The choice `commit_and_clean_tree_in_the_record` of the G-b renewal record (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `not_required`, `required`
- **What says it is undecided:** `data/manifests/gb_renewal_record.json` `/choices/commit_and_clean_tree_in_the_record` is `null`; `data/manifests/gb_renewal_record.json` `/status` is `"not_decided"`
- **No closure gate:** the choice is a field of the renewal record (D152) and has no gate of its own in the closure spec
- **What an answer touches:** the record the probe is bound to; it grants nothing (`data/manifests/gb_renewal_record.json`); the scripted records the record check must refuse (`data/manifests/gb_renewal_design.json` `/decision_record/controls`)
- **Recorded by:** a dated entry, and data/manifests/gb_renewal_record.json filled in and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record grants nothing. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-grant-label-rules`

- **Question:** Whether the label and placement rules of a grant are the wanted ones, and whether a hidden withdrawal keeps withdrawing (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `ISSUES.md` still says: "Left to the operator: whether the label `**Access:**` and the placement rules are the wanted ones"
- **Closure gates:** `issue-22-grant-label-rules` is open, stage `before_tag`, blocks `issue-22-probe-authorization`
- **What an answer touches:** the reader of the authorization line (`src/contabench/frozen.py`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/LEAK_PROBE_OPERATOR_PACKET.md`.

#### `gb-frozen-seed-call`

- **Question:** Whether a public generator run at the seed of test_frozen is an access under D058, and whether generate_full_split should refuse it (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** “If the operator rules on the frozen-seed call, the refusal belongs in `generators/suite.py` under its own entry”
- **What says it is undecided:** `DECISIONS.md` still says: "whether a public generator run at the seed of `test_frozen` is an access under D058 and whether `generate_full_split` should refuse it (it does not;"
- **No closure gate:** D152 names the question and the closure spec has no gate for it; issue-22-other-frozen-paths is an engineering gate of the session
- **What an answer touches:** a refusal there moves the engine fingerprint (make manifests) (`src/contabench/generators/suite.py`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/GB_RENEWAL_PROTOCOL.md`.

#### `gb-probe-authorization`

- **Question:** When one probe of test_frozen is authorized, on the final engine (issue 22; D152)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `AUTHORIZES-TEST-FROZEN-ACCESS`
- **What says it is undecided:** `data/manifests/leak_probe_access.json` `/accesses/0/authorized_by` is `null`; `data/manifests/leak_probe_access.json` has no `/accesses/1`; `data/manifests/gb_renewal_record.json` `/measured` is `null`
- **Closure gates:** `issue-22-probe-authorization` is open, stage `before_tag`, waits on `freeze:seed-decision`, `issue-22-failed-probe-rule`, `issue-22-grant-label-rules`, `issue-22-prior-accesses`, blocks `action:tag`, `freeze:leak-evidence-current`
- **Comes after:** `gb-accesses-before-d058` (closure matrix, `issue-22-probe-authorization` after `issue-22-prior-accesses`); `gb-grant-label-rules` (closure matrix, `issue-22-probe-authorization` after `issue-22-grant-label-rules`); `gb-if-the-probe-fails` (closure matrix, `issue-22-probe-authorization` after `issue-22-failed-probe-rule`); `gb-seed` (closure matrix, `issue-22-probe-authorization` after `freeze:seed-decision`)
- **What an answer touches:** the access ledger the probe appends to (`data/manifests/leak_probe_access.json`); the record the probe fills (`data/manifests/gb_renewal_record.json` `/measured`)
- **Recorded by:** a dated entry carrying the authorization line read by contabench.frozen (docs/LEAK_PROBE_OPERATOR_PACKET.md). Packet: `docs/LEAK_PROBE_OPERATOR_PACKET.md`.


### Hosted CI and the tag (issue 16)

#### `ci-tag-commit-rule`

- **Question:** Whether the tag goes on the content commit that was observed or on the recording commit after it (issue 16; D144)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `content_commit`, `recording_commit`
- **What says it is undecided:** `docs/CI_RECEIPT.md` still says: "What a tag or a held-out run should require is the operator's to decide, and no entry decides it"
- **Closure gates:** `issue-16-tag-commit-rule` is open, stage `before_tag`, blocks `action:tag`, `verifier-ci-head-recorded`
- **What an answer touches:** the states the head gate accepts by default (`scripts/ci_receipt.py`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/CI_RECEIPT.md`.

#### `ci-ci-head-check-rule`

- **Question:** Whether recording_only_since_green is accepted by make ci-head-check, and whether that check is a condition of the tag (issue 16; D144)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `docs/CI_RECEIPT.md` still says: "What a tag or a held-out run should require is the operator's to decide, and no entry decides it"
- **Closure gates:** `issue-16-ci-head-check-rule` is open, stage `unstaged`
- **What an answer touches:** the states the head gate accepts by default (`scripts/ci_receipt.py`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/CI_RECEIPT.md`.

#### `ci-reattempt-rule`

- **Question:** Whether a green attempt after a red attempt of the same commit counts as green for a tag (issue 16; D144)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `docs/CI_RECEIPT.md` still says: "What a tag or a held-out run should require is the operator's to decide, and no entry decides it"
- **Closure gates:** `issue-16-reattempt-rule` is open, stage `unstaged`
- **What an answer touches:** the states the head gate accepts by default (`scripts/ci_receipt.py`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/CI_RECEIPT.md`.

#### `ci-recording-and-derived-state`

- **Question:** Whether recording_and_derived_since_green becomes an accepted state of make ci-head-check (issue 16; D144)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `\| Leave the gate as it is \|`, `\| Accept the third state by default \|`, `\| Stop printing the receipt's digest \|`, `\| Make the table a recording path \|`, `\| Keep the receipt out of the consequences search \|`
- **What says it is undecided:** `docs/CI_RECEIPT.md` still says: "whether `recording_and_derived_since_green` should become one (D144)"; `scripts/ci_receipt.py` still says: "HEAD_STATES_ACCEPTED = ("observed_green", "recording_only_since_green")"
- **No closure gate:** the closure gate issue-16-ci-head-check-rule names recording_only_since_green only; D144 asks this of a third state, and the register adds no gate
- **What an answer touches:** the table of options and their costs (`docs/CI_RECEIPT.md`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/CI_RECEIPT.md`.

#### `ci-run-displacement-policy`

- **Question:** Which kinds of run listed after an exact stored observation of the same commit displace that observation, especially a cancelled run with partial success and no failed evidence read? (issue 16; D161, D163, D270, D273, D297)
- **Decision:** `null`; decided by `null`. Whose: operator.
- **Options the tree lists:** `latest_listed_run_that_concluded_something`, `latest_listed_run`, `latest_run_that_was_not_cancelled_whole`, `latest_concluded_run_unless_inconclusive_cancellation`, `latest_run_on_the_observed_branch`
- **What says it is undecided:** `data/integration/ci_run_displacement_operator_packet.json` `/decision` is `null`
- **No closure gate:** D163 leaves the displacement rule to the operator and this register does not add a closure gate; the red receipt check remains the mechanical blocker until a dated decision or lawful new evidence changes the facts
- **What an answer touches:** the exact job facts and the effect of every candidate rule on every committed row (`data/integration/ci_run_displacement_operator_packet.json` `/committed_rows`); the rule in force in the receipt ledger check (`scripts/ci_receipt.py`); the candidate rules and exact cancellation kinds (`scripts/ci_run_displacement.py`); the validation cascade each adoption or rollback must survive (`data/integration/ci_run_displacement_operator_packet.json` `/validation_cascade`); the rollback invariants and per-policy rollback semantics (`data/integration/ci_run_displacement_operator_packet.json` `/rollback_semantics`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/CI_HEAD_NEXT_STEP.md`.


### Statute-mutant report (issue 21)

#### `mutants-report-policy`

- **Question:** What keeps the mutation report from falling behind the suite (issue 21; D139)
- **Decision:** `null`; decided by `null`. Whose: owner.
- **Options the tree lists:** `decided`
- **What says it is undecided:** `ISSUES.md` still says: "**Open:** issue-21-mutant-report-policy, as before."
- **Closure gates:** `issue-21-mutant-report-policy` is open, stage `unstaged`
- **What an answer touches:** the freshness file, which make validate does not check (`data/manifests/statute_mutants_freshness.json` `/state`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md).


### Legal findings (D151, issue 32)

#### `legal-l2`

- **Question:** Which policy the engine takes for finding L2 (issue 32; D151)
- **Decision:** `null`; decided by `null`. Whose: operator, with an answer from: professional.
- **Options the tree lists:** `tree`, `out_of_scope`, `refuse_pair`, `is_only`, `ipi_only`
- **What says it is undecided:** `data/manifests/legal_l234_review_evidence.json` `/questions/an_answer_is_in_the_tree` is `false`; `data/manifests/selective_pair_decision_packages.json` `/decides_nothing` is `true`
- **Closure gates:** `issue-32-legal-scope` is open, stage `before_tag`, blocks `freeze:leak-evidence-current`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** what each policy needs (engine edits move the RFB receipt and the fingerprint) (`data/manifests/selective_pair_decision_packages.json` `/options/L2`); the prototyped patches and the items they move (`data/manifests/legal_l234_review_evidence.json` `/prototypes/prototypes`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`.

#### `legal-l3`

- **Question:** Which policy the engine takes for finding L3 (issue 32; D151)
- **Decision:** `null`; decided by `null`. Whose: operator, with an answer from: professional.
- **Options the tree lists:** `tree`, `out_of_scope`, `refuse_pair`, `charge_on_sale_value`
- **What says it is undecided:** `data/manifests/legal_l234_review_evidence.json` `/questions/an_answer_is_in_the_tree` is `false`; `data/manifests/selective_pair_decision_packages.json` `/decides_nothing` is `true`
- **Closure gates:** `issue-32-legal-scope` is open, stage `before_tag`, blocks `freeze:leak-evidence-current`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** what each policy needs (engine edits move the RFB receipt and the fingerprint) (`data/manifests/selective_pair_decision_packages.json` `/options/L3`); the prototyped patches and the items they move (`data/manifests/legal_l234_review_evidence.json` `/prototypes/prototypes`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`.

#### `legal-l4`

- **Question:** Which option finding L4 takes: the pre-2027 personal-consumption credit denial (issue 32; D151)
- **Decision:** `null`; decided by `null`. Whose: operator, with an answer from: professional.
- **Options the tree lists:** `- **A. Declare it.**`, `- **B. Cite the legacy texts.**`, `- **C. Drop the effect before 2027.**`, `- **D. Keep the flag false through 2026 in the generator`
- **What says it is undecided:** `data/manifests/l4_credit_evidence.json` `/correction_made` is `false`; `data/manifests/legal_l234_review_evidence.json` `/questions/an_answer_is_in_the_tree` is `false`
- **Closure gates:** `issue-32-l4-personal-consumption-credit` is open, stage `before_tag`, blocks `freeze:leak-evidence-current`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
- **What an answer touches:** the dev and val_cal items whose gold an option moves (`data/manifests/l4_credit_evidence.json` `/affected_items`)
- **Recorded by:** a dated entry of DECISIONS.md carrying the signing line of the closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md). Packet: `docs/L4_REVIEW_PACKET.md`.


### Integration validation and CI recording (D160, D178, D208, D217, issue 16)

#### `push-gate-installation-policy`

- **Question:** Whether integration clones must install the local pre-push hook, whether installation stays optional with unproven pushes disclosed, or whether local installation is required while owner-hosted enforcement is sought (issue 16; D160, D178, D208, D217)
- **Decision:** `null`; decided by `null`. Whose: owner.
- **Options the tree lists:** `require_local_hook_installation_in_integration_clones`, `keep_local_hook_optional_and_disclose_unproven_pushes`, `require_local_installation_and_seek_hosted_enforcement`
- **What says it is undecided:** `data/integration/push_gate_merge_chain_policy_state.json` `/push_gate_installation/decision` is `null`; `data/integration/merge_validation_structural_barrier/wave9-integrated.json` `/push_gate_installation/decision/status` is `"open_not_decided"`
- **No closure gate:** D160 and D208 leave hook installation and any project-level gate outside the closure spec; this row packages that policy question without adding a gate or weakening validation
- **What an answer touches:** the installation choices, the machine-local boundary and the scripted rehearsal rows (`data/integration/merge_validation_structural_barrier/wave9-integrated.json` `/push_gate_installation`); which refs and merge-chain policy the hook would enforce if installed (`data/integration/push_gate.json`); the operator-facing integration order and its disclosure that the hook is local (`docs/INTEGRATION_ORDER.md`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md`.


### Integration validation and CI recording (D178, D196, D208, D217, issue 16)

#### `merge-chain-validation-policy`

- **Question:** Whether future integration validation keeps the recursive decision-scope representation and collects exact red receipts, redesigns that representation, changes future integration order, or combines the redesigns while historical red and missing evidence remains unchanged (issue 16; D178, D196, D208, D217)
- **Decision:** `null`; decided by `null`. Whose: owner.
- **Options the tree lists:** `keep_recursive_representation_and_collect_exact_red_receipts`, `redesign_decision_scope_for_future_merges`, `change_future_integration_order_without_changing_validation`, `combine_decision_scope_and_integration_order_redesign`
- **What says it is undecided:** `data/integration/push_gate_merge_chain_policy_state.json` `/merge_chain_validation/decision` is `null`; `data/integration/merge_validation_structural_barrier/wave9-integrated.json` `/owner_or_operator_question/status` is `"open_not_decided"`
- **No closure gate:** D208 explicitly adds no closure gate: the question changes prospective integration design and evidence collection, not the registered validation standard
- **What an answer touches:** the controlled merge-chain policy choices and what each cannot repair (`data/integration/merge_validation_structural_barrier/wave9-integrated.json` `/merge_chain_policy_options_not_chosen`); the wave-9 merge heads whose historical not_validated state no prospective policy may rewrite (`data/integration/merge_validation_structural_barrier/wave9-integrated.json` `/source_state/rows`); the exact merge-head receipts and immutable red history any policy must preserve (`docs/MERGE_VALIDATION_BACKFILL.md`)
- **Recorded by:** a dated entry of DECISIONS.md that states the answer in words, with the edit it names made under that entry. Packet: `docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md`.

### Answered in one entry

- `loss-risk-adjusted-c-under`, `loss-selic-interest`, `loss-self-correction-charge`, `loss-c-over-friction`, `loss-principal`, `loss-h5-lists-risk-adjusted`: `ISSUES.md` says "an entry before the tag answers (1) to (6)"

### Order

- Layer 0: `ci-ci-head-check-rule`, `ci-reattempt-rule`, `ci-recording-and-derived-state`, `ci-run-displacement-policy`, `ci-tag-commit-rule`, `defects-adversarial-only-catch`, `gb-accesses-before-d058`, `gb-commit-and-clean-tree-in-the-record`, `gb-frozen-seed-call`, `gb-generator-changes-before-the-tag`, `gb-grant-label-rules`, `gb-if-the-probe-fails`, `gb-one-entry-one-probe`, `gb-seed`, `legal-l2`, `legal-l3`, `legal-l4`, `loss-c-over-friction`, `loss-h5-lists-risk-adjusted`, `loss-h5-wording`, `loss-principal`, `loss-risk-adjusted-c-under`, `loss-self-correction-charge`, `loss-selic-interest`, `merge-chain-validation-policy`, `mutants-report-policy`, `push-gate-installation-policy`, `review-q1`, `review-q2`, `review-q3`, `review-q4`, `review-q5`, `review-q6`, `strict-amount-type`, `strict-flagged-token-rule`, `strict-t1-real-envelope`
- Layer 1: `gb-probe-authorization`

### What the committed lists of questions hold, and the row for each

- `data/manifests/review_blind_minimum.json#/questions`: `Q1` → `review-q1`, `Q2` → `review-q2`, `Q3` → `review-q3`, `Q4` → `review-q4`, `Q5` → `review-q5`, `Q6` → `review-q6`
- `data/manifests/loss_profile_sensitivity.json#/choices`: `risk_adjusted_c_under` → `loss-risk-adjusted-c-under`, `selic_interest` → `loss-selic-interest`, `self_correction_charge` → `loss-self-correction-charge`, `c_over_friction` → `loss-c-over-friction`, `principal` → `loss-principal`, `h5_lists_risk_adjusted` → `loss-h5-lists-risk-adjusted`
- `data/manifests/strict_json_signoff.json#/choices`: `amount_type` → `strict-amount-type`, `t1_real_envelope` → `strict-t1-real-envelope`
- `data/manifests/gb_renewal_record.json#/choices`: `accesses_before_d058` → `gb-accesses-before-d058`, `seed` → `gb-seed`, `generator_changes_before_the_tag` → `gb-generator-changes-before-the-tag`, `if_the_probe_fails` → `gb-if-the-probe-fails`, `one_entry_one_probe` → `gb-one-entry-one-probe`, `commit_and_clean_tree_in_the_record` → `gb-commit-and-clean-tree-in-the-record`
- `data/manifests/legal_l234_review_evidence.json#/findings`: `L2` → `legal-l2`, `L3` → `legal-l3`, `L4` → `legal-l4`

### Operator decision gates of the closure matrix outside the issues in scope

Read from the closure matrix and not detailed here; `docs/CLOSURE_SIGNOFF_PACKETS.md` has each.

| Gate | Issue | State | Stage |
|---|---|---|---|
| `review-t7-bound` | 1 | open | `unstaged` |
| `review-not-gated-report-rule` | 1 | open | `before_tag` |
| `review-minimum-files-rule` | 1 | open | `unstaged` |
| `issue-2-anchor-a` | 2 | open | `unstaged` |
| `issue-17-t1-chain-level` | 17 | open | `before_tag` |
| `issue-12-history` | 12 | open | `unstaged` |
| `issue-14-pilot-path` | 14 | open | `before_tag` |
| `issue-19-frame` | 19 | open | `before_tag` |
| `issue-20-rehearsal-config` | 20 | open | `before_tag` |
| `issue-23-component-reading` | 23 | open | `before_tag` |
| `issue-23-arm-name` | 23 | open | `unstaged` |
| `issue-24-planalto-archive` | 24 | open | `unstaged` |
| `issue-24-live-recheck-procedure` | 24 | open | `unstaged` |
| `issue-24-struck-ordinal-sign` | 24 | open | `before_tag` |
| `issue-26-number-channel` | 26 | open | `before_tag` |
| `issue-26-floor-registration` | 26 | open | `unstaged` |
| `issue-27-fields-contract` | 27 | open | `before_tag` |
| `issue-28-claims-masks` | 28 | open | `unstaged` |
| `issue-29-simples-edges` | 29 | open | `before_tag` |
| `issue-30-paper-choice` | 30 | open | `before_paper` |

### Operator records of the paper roadmap

| Record | Issue | Still open | Row here |
|---|---|---|---|
| `paper-choice` | 30 | yes | none; outside the scope |
| `h-four-reading` | 18 | yes | none; outside the scope |
| `h-four-key` | 18 | yes | none; outside the scope |
| `strict-parsing-signoff` | 25 | yes | `strict-t1-real-envelope` |
| `strict-parsing-amount` | 25 | yes | `strict-amount-type` |
| `strict-parsing-envelope` | 25 | yes | `strict-t1-real-envelope` |

### Sentences that say the operator acted

6 flagged, 0 not on the list. The listed ones, each with why it is not a decision of a row:

- `DECISIONS.md`: "- **Decision:** The operator chose (e) of D042." — a decision the operator did take, recorded in D043 (the pilot withdrawal); it is outside the issues in scope and no row of the register is about it
- `ISSUES.md`: "The operator chose D042's choice (e):" — the same decision of D043, quoted under issue 14; outside the scope of the register
- `DECISIONS.md`: "that the operator signed is a matter of the commit and of review." — the end of a sentence split by the reader at a colon; it says what would show a signature, not that one exists
- `docs/CLOSURE_SIGNOFF_PACKETS.md`: "- **Question or task:** The operator signed the reading of H4:" — the title of the freeze item h4-reading-signed, a condition to be met; data/manifests/h4_signoff.json is unsigned (issue 18, outside the scope)
- `docs/FREEZE.md`: "\| `h4-reading-signed` \| before tag \| The operator signed the reading of H4:" — the same freeze item title in the table of docs/FREEZE.md; the record is unsigned
- `docs/CI_HEAD_NEXT_STEP.md`: "put in force before the operator answered \|" — the words say the operator had not answered; the sentence is about the cost of a rule a lane put in force, not about an operator decision

### Refusals tried on scripted trees

24 of 24 behaved as expected.

| Scripted case | Has to be refused | Refused | As expected |
|---|---|---|---|
| the tree and the register as committed | no | no | yes |
| a row decided with no entry named | yes | yes | yes |
| a row decided by an entry DECISIONS.md does not have | yes | yes | yes |
| a row decided by an entry written before the register | yes | yes | yes |
| a row decided by an entry that exists while nothing in the tree moved | yes | yes | yes |
| a row decided for an option nobody offered | yes | yes | yes |
| a record filled in while the register says undecided | yes | yes | yes |
| a signing line standing on a gate while the register says undecided | yes | yes | yes |
| the sentence a row rests on is gone | yes | yes | yes |
| a record gains a choice no row names | yes | yes | yes |
| a row names a gate the closure matrix does not have | yes | yes | yes |
| a row is removed and its gate is left with no row | yes | yes | yes |
| two rows wait on each other | yes | yes | yes |
| a row with no consequence named | yes | yes | yes |
| a row with no state that says undecided | yes | yes | yes |
| prose: the operator decided | yes | yes | yes |
| prose: the owner decided | yes | yes | yes |
| prose: signed by the operator | yes | yes | yes |
| prose: the operator's decision is | yes | yes | yes |
| prose: in Portuguese | yes | yes | yes |
| prose: a sentence that says nothing is decided | no | no | yes |
| prose: a waiver whose sentence is gone | yes | yes | yes |
| a record appears where the register says none is while undecided | yes | yes | yes |
| a row decided while a row that comes first is undecided | yes | yes | yes |

### Limits

1. The register is a hand-kept list. That every question the tree leaves to the operator is in it is checked only where a committed file lists the questions: the choices of the two records, the questions of the review packet, the choices of the loss-profile packet, the findings of the legal evidence, and the operator decision gates of the closure matrix under the issues in scope. A question stated only in a sentence of an issue or an entry is in the register because someone read it.
2. The prose reader is a list of patterns. It does not read a passive with no agent, a decision attributed to the owner, the author or a pronoun, a claim spread over two sentences, a table cell, a commit message, or a file that is not Markdown or a paper source. Any word of the open list anywhere in a sentence exempts the sentence, so a sentence that says one thing is decided and another is not is not flagged.
3. A row counts as undecided on the committed states it names. A state that would move with a decision and is not named by its row is not watched by this file.
4. The gate states are read from the committed closure matrix, which its own check holds to the tree; the signing lines are read from DECISIONS.md with the closure matrix's reader. The strict-parsing signing line and the authorization line are read by their own tools and are watched here through the records those tools hold.
5. What an answer touches is given as pointers into the packets; this file computes none of it, and a packet that is wrong is wrong here too.
6. A dependency is either read from the closure matrix or typed with the committed sentence it rests on; that the sentence means a dependency is a reading.
7. The refusal of a decided row was exercised on scripted trees in memory only; no row has ever been decided, so no real decision has passed through this check.
<!-- END GENERATED: operator-decision-register -->
