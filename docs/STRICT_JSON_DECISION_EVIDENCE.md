# Strict parsing: the prediction beside the walk, for the operator's two choices

`ISSUES.md` issue 25 leaves two choices to the operator: the type of an amount and the envelope
of a T1-Real answer. Three committed sources speak to them. `docs/STRICT_JSON_OPERATOR_PACKET.md`
counts what each policy reads. `docs/STRICT_JSON_POLICY_CONSEQUENCES.md` predicts, from committed
files and without walking anything, what each policy moves. `docs/STRICT_JSON_MIGRATION.md` is
the rehearsal that walked five scenarios on copies and walked them back. This document reads the
three side by side and adds what none of them tried. It chooses no policy, writes no signature
and changes no parser (`DECISIONS.md` D150).

Every figure is below the generated marker and comes from
`data/manifests/strict_json_decision_evidence.json`, which
`scripts/strict_json_decision_evidence.py` builds (`make strict-json-evidence`) and
`tests/test_strict_json_decision_evidence.py` rebuilds. No model is called and no `test_frozen`
item is built. No withdrawn row is scored.

## How to read each section

**1. What this rests on.** Whether the rehearsal is of this tree, how many runs it is, and
whether the consequences manifest is current. If a bound file differs, the sections below
describe another tree.

**2. The options.** One row per policy. "Walked alone" is a scenario of the rehearsal that moves
that policy and nothing else. A policy that was not walked has predictions only. The last column
is what `scripts/strict_json_migration.py signoff-check` would say today of a signature that
names the policy with the tree's policy on the other axis.

**3. Prediction against walk.** The consequences manifest lists the committed files that hold a
hash a parser change moves. The rehearsal lists the files a copy ended with different bytes in.
The two lists are not the same list, and the difference is work a signature leaves: a file
predicted stale that no walk moved is stale after the signature until its own target runs, and
some of those take hours. A file a walk moved that the prediction does not list was missed by
the hash search. Rows, summary values and README rows are compared as counts, and the README
rows as text.

**4. Composition.** One scenario moves both parsers. If it is the union of the two scenarios that
move one each, then a pair nobody walked can be read from its single walks with some reason.
The section says where that holds for the walked pair and where it does not. It is one pair.

**5. Restoration.** What each stage of the rehearsal restored. Then a narrower check made here
for every pair, walked or not: the source variant is written into a temporary copy of the two
parser files and the tree's is written back, and every route from one pair to another is tried.
That is the first and the last step of a migration, not the steps between.

**6. Source variants read hostile text.** The rehearsal compared each walked variant with the
packet's policy on its own corpus, in a copy. Here every variant, the unwalked one included, is
compiled in memory as the module it would be and reads three sets: the hostile probes of the
consequences manifest, which the rehearsal's corpus does not hold; that corpus; and texts
written against the variants' own code. A difference would mean the parser a signature installs
is not the policy the packet describes.

**7. The signature gate.** `check_record` is called on a signed record and a signing line that
exist only in memory, under an entry id no entry has, for every pair: with the parsers moved,
with the parsers as they are, withdrawn, and with no signing line. Then the signing-line reader
reads lines written to mislead it. Nothing is written to `DECISIONS.md` or to the record.

**8. Paper, amendments, tests and sentences.** What the walks did to the generated paper files
and the pending amendments beside the prediction; the tests that fail after a walk because they
pin the reading being changed; the sentences that are changed by hand.

## What the comparison says, and does not

Read with the tables; the counts are there and not here.

- The walk moved fewer files than the hash search predicted, in every scenario. The rest are
  not errors of either: they are reports and records with their own targets, some slow, and
  one records past trees and is never rebuilt. A signature commit that runs only the walked
  steps leaves them stale.
- The walk moved one generated paper file the prediction does not list. The hash search finds
  files that hold a hash; that file follows the tree some other way. The consequences document
  already names this limit of the search; here it has a first instance.
- The predicted README rows are, as text, the rows the copies ended with, and the predicted
  row and summary counts are the walked ones. On the envelope the prediction and the walk
  agree where both exist.
- The walked pair is not the plain union of its single walks in the files it moved: it rebuilt
  a file the single walks leave on purpose, and one manifest moved in more values. The failing
  tests are the union.
- No source variant read any text here differently from its policy, the unwalked one included.
  That is agreement on the texts tried, by one author, in memory.
- The gate refuses a signature for every pair no scenario walks, and for every pair while the
  parsers are as they are. A choice of an unwalked pair therefore needs a scenario added to
  the rehearsal and the rehearsal run again before it can be signed; the choice of the tree's
  pair needs neither.
- The signing-line reader let three of the lines tried stand: the same text with Windows line
  ends, the first of two lines in one entry, and a line that names a policy the packet does
  not have. The last is in force for the reader and is refused one step later, by the gate,
  which then fails whatever the record says; it does not move a parser. A line between two
  lines that hold only a no-break space signs nothing here.

## Limits

- One rehearsal run, one machine, one interpreter. A second run that differed would change
  sections 2 to 5 and 8.
- The comparison is between two artifacts written by scripts of this repository. It finds
  where they disagree; where both are wrong in the same way it finds nothing.
- The in-memory module is the parser alone. A caller that imports the parser was not rebuilt
  around the variant; the rehearsal's copies did that for the walked scenarios only.
- The signature tried against the gate uses an entry id and a date that exist nowhere. It
  shows what the gate says, not what an operator would sign.
- This file holds no SHA-256 on purpose, so it is not one of the files the consequences
  manifest has to follow. It is current when the script rebuilds it byte for byte.

## Measurements

<!-- BEGIN GENERATED: strict-json-decision-evidence -->

Generated by `scripts/strict_json_decision_evidence.py` from `data/manifests/strict_json_decision_evidence.json`. The first policy of each axis is the tree's. Nothing here is a choice.

### 1. What this rests on

Rehearsal: 5 of 5 scenarios held, in 1 invocation of commit `054b546` (0 paths differing from it, 0 stages taken from a checkpoint); runs this rests on: 1. Bound files that differ from this tree: none. Problems of the run record: 0. Consequences manifest is what the tree produces: yes. Sign-off record: `unsigned`; signatures in force in `DECISIONS.md`: none.

### 2. The options, one row each

`amount_type`:

| Policy | Walked alone | Walked in a pair | T1-Real rows predicted to move | README rows predicted to change | Withdrawn pilot rows read differently | Files predicted stale | Files the walk moved | Focused tests failing after the walk | Sentences that stop being true | Hostile probes the tree reads / of them refused | Walk restored every byte | Gate refuses a signature of it alone today |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `number_any` | the tree | none | 0 | 0 | 0 | 0 | not walked | not walked | 0 | 14 / 0 | not walked | no |
| `number_plain` | yes | none | 0 | 0 | 0 | 26 | 6 | 7 | 3 | 14 / 2 | yes | no |
| `string_only` | yes | `string_only_and_one_object_bare_or_fenced` | 0 | 0 | 0 | 26 | 6 | 9 | 3 | 14 / 3 | yes | no |

`t1_real_envelope`:

| Policy | Walked alone | Walked in a pair | T1-Real rows predicted to move | README rows predicted to change | Withdrawn pilot rows read differently | Files predicted stale | Files the walk moved | Focused tests failing after the walk | Sentences that stop being true | Hostile probes the tree reads / of them refused | Walk restored every byte | Gate refuses a signature of it alone today |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `first_to_last_brace` | the tree | none | 0 | 0 | 0 | 0 | not walked | not walked | 0 | 11 / 0 | not walked | no |
| `object_first_then_text` | yes | none | 0 | 0 | 0 | 26 | 6 | 3 | 3 | 11 / 3 | yes | no |
| `one_object_bare_or_fenced` | yes | `string_only_and_one_object_bare_or_fenced` | 31 | 3 | 0 | 29 | 9 | 5 | 4 | 11 / 4 | yes | no |
| `one_bare_object` | no | none | 82 | 3 | 0 | 29 | not walked | not walked | 4 | 11 / 4 | not walked | yes |

### 3. Prediction against walk

| Scenario | Files predicted stale | Files the walk moved | In both | T1-Real rows predicted / walked | Summary values predicted / walked | README rows predicted / lines the walk added | Predicted README rows are the copy's rows |
|---|---|---|---|---|---|---|---|
| `amount_number_plain` | 26 | 6 | 4 | 0 / 0 | 0 / 0 | 0 / 0 | yes |
| `amount_string_only` | 26 | 6 | 4 | 0 / 0 | 0 / 0 | 0 / 0 | yes |
| `envelope_object_first_then_text` | 26 | 6 | 4 | 0 / 0 | 0 / 0 | 0 / 0 | yes |
| `envelope_one_object_bare_or_fenced` | 29 | 9 | 4 | 31 / 31 | 39 / 39 | 3 / 3 | yes |
| `string_only_and_one_object_bare_or_fenced` | 29 | 11 | 5 | 31 / 31 | 39 / 39 | 3 / 3 | yes |

Predicted stale and not moved by a walk (stale after a signature until its target runs):

| File | Written by | Scenarios that left it | Named by the rehearsal as not rebuilt |
|---|---|---|---|
| `data/manifests/claims_gate_mutation.json` | make claims-mutation | 2 of 5 | no |
| `data/manifests/decision_scope.json` | make decision-scope; it names the trees of past entries and follows the fingerprint when an entry is next written on the line | 5 of 5 | no |
| `data/manifests/evidence_completion_matrix.json` | make evidence-completion-matrix | 5 of 5 | no |
| `data/manifests/evidence_provenance.json` | make evidence-provenance | 5 of 5 | no |
| `data/manifests/operator_evidence_endgame.json` | make operator-evidence-endgame | 5 of 5 | no |
| `data/manifests/operator_evidence_execution_matrix.json` | make operator-evidence-execution-matrix | 5 of 5 | no |
| `data/manifests/operator_evidence_reversal_atlas.json` | make operator-evidence-reversal-atlas | 5 of 5 | no |
| `data/manifests/operator_execution_runbook.json` | make operator-execution-runbook | 5 of 5 | no |
| `data/manifests/owner_operator_prerequisites.json` | make owner-operator-prerequisites | 5 of 5 | no |
| `data/manifests/recollection_inventory.json` | make recollection-inventory | 2 of 5 | no |
| `data/manifests/recollection_plan.json` | make recollection-plan | 4 of 5 | yes |
| `data/manifests/reproducibility_boundary.json` | PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write | 5 of 5 | no |
| `data/manifests/statute_control_reproducibility.json` | make statute-control-evidence | 5 of 5 | no |
| `data/manifests/statute_freshness_endgame.json` | make statute-freshness-endgame | 5 of 5 | no |
| `data/manifests/statute_mutant_rerun_readiness.json` | make statute-mutant-rerun-readiness | 5 of 5 | no |
| `data/manifests/statute_mutants_freshness.json` | make statute-mutants-freshness | 5 of 5 | no |
| `data/manifests/statute_mutants_report.json` | make statute-mutants (over an hour) | 5 of 5 | no |
| `data/manifests/statute_report_adoption.json` | make statute-report-adoption | 5 of 5 | no |
| `data/manifests/statute_report_adoption_history.json` | make statute-report-adoption; it names the trees of past runs | 5 of 5 | no |
| `data/manifests/strict_json_decision_packages.json` | make strict-json-packages | 2 of 5 | no |
| `data/manifests/strict_json_migration_rehearsal.json` | make strict-json-rehearsal (one long process) | 5 of 5 | no |
| `data/manifests/strict_json_migration_rehearsal_run.json` | make strict-json-rehearsal (one long process) | 5 of 5 | no |
| `data/manifests/strict_json_rehearsal_dry_run.json` | make strict-json-rehearsal-dry-run | 5 of 5 | no |
| `docs/DECISION_SCOPE.md` | make decision-scope; it names the trees of past entries and follows the fingerprint when an entry is next written on the line | 5 of 5 | no |
| `docs/OPERATOR_EXECUTION_RUNBOOK.md` | make operator-execution-runbook | 5 of 5 | no |

Moved by a walk and not in the predicted list:

| File | What it is | Scenarios that moved it |
|---|---|---|
| `README.md` | the README; predicted as rows of its T1-Real table, not as a hash | 2 of 5 |
| `paper/generated/tab-evidence-matrix.tex` | not found by the hash search and predicted nowhere | 5 of 5 |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | a T1-Real file; predicted as rows and summary values, not as a hash | 2 of 5 |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60_summary.json` | a T1-Real file; predicted as rows and summary values, not as a hash | 2 of 5 |
| `src/contabench/eval/t1_real.py` | the parser the scenario edits | 3 of 5 |
| `src/contabench/harness/api_runner.py` | the parser the scenario edits | 3 of 5 |

### 4. Composition: the walked pair beside its two single walks

`string_only_and_one_object_bare_or_fenced` beside `amount_string_only`, `envelope_one_object_bare_or_fenced`. Files the pair moved and neither single walk did: `data/manifests/recollection_plan.json` (left unbuilt by the single walks on purpose: `data/manifests/recollection_plan.json`). Files a single walk moved and the pair did not: none. Files both moved, described unlike either single walk: `data/manifests/gold_hashes.json`. Focused tests failing are the union of the two: yes. Gates failing after the migration are the union: yes.

### 5. Restoration

| Stage | Steps failed | Reversal steps failed | Reversal walks the same steps | Every byte as before | Files left different | Files added or removed | Caches left |
|---|---|---|---|---|---|---|---|
| `untouched_copy` | 0 of 8 | no reversal | n/a | yes | 0 | 0 | 0 |
| `amount_number_plain` | 0 of 8 | 0 of 8 | yes | yes | 0 | 0 | 0 |
| `amount_string_only` | 0 of 8 | 0 of 8 | yes | yes | 0 | 0 | 0 |
| `envelope_object_first_then_text` | 0 of 8 | 0 of 8 | yes | yes | 0 | 0 | 0 |
| `envelope_one_object_bare_or_fenced` | 0 of 8 | 0 of 8 | yes | yes | 0 | 0 | 0 |
| `string_only_and_one_object_bare_or_fenced` | 0 of 9 | 0 of 9 | yes | yes | 0 | 0 | 0 |

Source variants on a temporary copy of the two parser files (no step walked, the tree not written):

| Pair | Walked by the rehearsal | Source recognised as the pair | As committed after |
|---|---|---|---|
| `number_any + first_to_last_brace` | no | yes | yes |
| `number_any + object_first_then_text` | yes | yes | yes |
| `number_any + one_object_bare_or_fenced` | yes | yes | yes |
| `number_any + one_bare_object` | no | yes | yes |
| `number_plain + first_to_last_brace` | yes | yes | yes |
| `number_plain + object_first_then_text` | no | yes | yes |
| `number_plain + one_object_bare_or_fenced` | no | yes | yes |
| `number_plain + one_bare_object` | no | yes | yes |
| `string_only + first_to_last_brace` | yes | yes | yes |
| `string_only + object_first_then_text` | no | yes | yes |
| `string_only + one_object_bare_or_fenced` | yes | yes | yes |
| `string_only + one_bare_object` | no | yes | yes |

Routes from a pair to a pair: 144 tried; routes whose bytes depend on where they began: 0.

Not restored by a walk back, whatever is done:

- DECISIONS.md: entries are never deleted, so a change that is signed and taken back leaves three entries (the signature, its withdrawal, the signature that walks back)
- data/manifests/strict_json_signoff.json: after a walk back it names the later entry and date, not the unsigned record it is today
- the history: the README table and the summaries under the other policy stay in the commits between, and a hosted run of each is recorded in data/manifests/ci_receipt.json
- a cache or clone made in between: eval/t1_real.py::run refuses a stored row that is not the tree's reading of its text, so rows written under one reader are not resumed under the other without setting their stored fields again
- data/manifests/statute_mutants_report.json: it holds the hash of each parser file; a report made in between is of the other parser and is stale after the walk back

Run on no copy:

- make validate, the whole test suite, make named-defects, make statute-mutants (the committed report of the last one hashes the two parser files and is stale under any source edit)
- gates that read git (ci-receipt-check, freeze-check): a copy has no history
- a live comparison with RFB: no policy touches a file of the RFB receipt
- test files: `tests/test_strict_json_migration.py`, `tests/test_replay.py`, `tests/test_arm_harnesses.py`, `tests/test_arm_harness_hardening.py`

### 6. Source variants read hostile text, in memory

21 comparisons, 0 with a difference.

| Axis | Policy | Compared by the rehearsal in a copy | Texts | Number | Read differently by the variant and the policy |
|---|---|---|---|---|---|
| `amount_type` | `number_any` | the tree | probes of the consequences manifest | 46 | 0 |
| `amount_type` | `number_any` | the tree | corpus of the rehearsal | 1869 | 0 |
| `amount_type` | `number_any` | the tree | texts aimed at the variants | 23 | 0 |
| `amount_type` | `number_plain` | yes | probes of the consequences manifest | 46 | 0 |
| `amount_type` | `number_plain` | yes | corpus of the rehearsal | 1869 | 0 |
| `amount_type` | `number_plain` | yes | texts aimed at the variants | 23 | 0 |
| `amount_type` | `string_only` | yes | probes of the consequences manifest | 46 | 0 |
| `amount_type` | `string_only` | yes | corpus of the rehearsal | 1869 | 0 |
| `amount_type` | `string_only` | yes | texts aimed at the variants | 23 | 0 |
| `t1_real_envelope` | `first_to_last_brace` | the tree | probes of the consequences manifest | 29 | 0 |
| `t1_real_envelope` | `first_to_last_brace` | the tree | corpus of the rehearsal | 777 | 0 |
| `t1_real_envelope` | `first_to_last_brace` | the tree | texts aimed at the variants | 27 | 0 |
| `t1_real_envelope` | `object_first_then_text` | yes | probes of the consequences manifest | 29 | 0 |
| `t1_real_envelope` | `object_first_then_text` | yes | corpus of the rehearsal | 777 | 0 |
| `t1_real_envelope` | `object_first_then_text` | yes | texts aimed at the variants | 27 | 0 |
| `t1_real_envelope` | `one_object_bare_or_fenced` | yes | probes of the consequences manifest | 29 | 0 |
| `t1_real_envelope` | `one_object_bare_or_fenced` | yes | corpus of the rehearsal | 777 | 0 |
| `t1_real_envelope` | `one_object_bare_or_fenced` | yes | texts aimed at the variants | 27 | 0 |
| `t1_real_envelope` | `one_bare_object` | no | probes of the consequences manifest | 29 | 0 |
| `t1_real_envelope` | `one_bare_object` | no | corpus of the rehearsal | 777 | 0 |
| `t1_real_envelope` | `one_bare_object` | no | texts aimed at the variants | 27 | 0 |

Texts aimed at the variants of `amount_type`, as each variant reads them:

| Probe | What it is | `number_any` | `number_plain` | `string_only` |
|---|---|---|---|---|
| `integer` | an integer, which the second reading never sees | 100 | 100 | unparsed |
| `capital_exponent` | a capital exponent | 1E+2 | unparsed | unparsed |
| `exponent_zero` | an exponent of zero | 1.0 | unparsed | unparsed |
| `fraction_only` | a fraction and no exponent | 100.0 | 100.0 | unparsed |
| `minus_zero_integer` | minus zero as an integer | 0 | 0 | unparsed |
| `overflow` | an exponent no double holds | unparsed | unparsed | unparsed |
| `underflow` | an exponent that underflows to zero | 1E-400 | unparsed | unparsed |
| `no_decimal` | an exponent Decimal refuses | unparsed | unparsed | unparsed |
| `escaped_key` | the key written with an escape | 1E+2 | unparsed | unparsed |
| `nested_same_key_plain_outside` | a plain amount, and the same key one level down with an exponent | 1.5 | 1.5 | unparsed |
| `nested_same_key_exponent_outside` | an exponent amount, and the same key one level down written plainly | 1E+2 | unparsed | unparsed |
| `exponent_elsewhere` | a plain amount beside a confidence with an exponent | 100.5 | 100.5 | unparsed |
| `letter_e_elsewhere` | the letter e in another value | 1.5 | 1.5 | unparsed |
| `null` | a null amount | no amount | no amount | no amount |
| `abstain_exponent` | an abstention | abstained | abstained | abstained |
| `string_exponent` | an exponent inside a string | unparsed | unparsed | unparsed |
| `fenced_exponent` | an exponent in a fence | 1E+2 | unparsed | unparsed |
| `bare_fence_fraction` | a fraction in a bare fence | 100.5 | 100.5 | unparsed |
| `past_double` | more digits than a double | 12345678901234567.89 | 12345678901234567.89 | unparsed |
| `fraction_of_4400_digits` | a fraction after more digits than Python converts to an integer | unparsed | unparsed | unparsed |
| `four_hundred_zeros` | a fraction of four hundred zeros and a one | 1E-401 | 1E-401 | unparsed |
| `list` | an exponent inside a list | unparsed | unparsed | unparsed |
| `abstain_null` | abstain written as null | unparsed | unparsed | unparsed |

Texts aimed at the variants of `t1_real_envelope`, as each variant reads them:

| Probe | What it is | `first_to_last_brace` | `object_first_then_text` | `one_object_bare_or_fenced` | `one_bare_object` |
|---|---|---|---|---|---|
| `fence` | one fence | 84713012 | 84713012 | 84713012 | unparsed |
| `bare_fence_then_text` | a bare fence, then text | 84713012 | 84713012 | unparsed | unparsed |
| `fence_on_one_line` | a fence on one line | 84713012 | 84713012 | 84713012 | unparsed |
| `text_before` | text before the object | 84713012 | unparsed | unparsed | unparsed |
| `text_after` | text after the object | 84713012 | 84713012 | unparsed | unparsed |
| `no_break_spaces` | no-break spaces around the object | 84713012 | 84713012 | 84713012 | 84713012 |
| `form_feed` | a form feed before the object | 84713012 | 84713012 | 84713012 | 84713012 |
| `unit_separator` | a unit separator before the object | 84713012 | 84713012 | 84713012 | 84713012 |
| `file_separator_after` | a file separator after the object | 84713012 | 84713012 | 84713012 | 84713012 |
| `line_separator` | a line separator before the object | 84713012 | 84713012 | 84713012 | 84713012 |
| `next_line_after_fence` | a next-line character after a fence | 84713012 | 84713012 | 84713012 | unparsed |
| `vertical_tabs_in_fence` | vertical tabs inside a fence | 84713012 | 84713012 | 84713012 | unparsed |
| `no_break_space_in_fence` | a no-break space after the tag | 84713012 | 84713012 | 84713012 | unparsed |
| `fence_crlf` | a fence with Windows line ends | 84713012 | 84713012 | 84713012 | unparsed |
| `fence_unclosed` | a fence that is not closed | 84713012 | unparsed | unparsed | unparsed |
| `fence_only_closed` | a closing fence and no opening one | 84713012 | 84713012 | unparsed | unparsed |
| `fence_in_a_fence` | a fence opened twice | 84713012 | unparsed | unparsed | unparsed |
| `empty_fence_then_object` | an empty fence, then the object | 84713012 | unparsed | unparsed | unparsed |
| `fence_then_empty_object` | a fence, then an empty object | unparsed | unparsed | unparsed | unparsed |
| `fence_then_fence_marks` | a fence, then another fence mark | 84713012 | 84713012 | unparsed | unparsed |
| `two_objects` | two objects with nothing between | unparsed | unparsed | unparsed | unparsed |
| `list_of_one` | the object inside a list | 84713012 | unparsed | unparsed | unparsed |
| `fenced_list` | a list inside a fence | 84713012 | unparsed | unparsed | unparsed |
| `abstention` | an abstention and no code | no code, abstained | no code, abstained | no code, abstained | no code, abstained |
| `abstention_after_text` | text, then an abstention | no code, abstained | unparsed | unparsed | unparsed |
| `fenced_abstention_then_text` | as the pilot wrote | no code, abstained | no code, abstained | unparsed | unparsed |
| `empty_object` | an empty object | unparsed | unparsed | unparsed | unparsed |

### 7. The signature gate, tried on a signature that is written nowhere

| Pair | Walked as | Signed, parsers moved | Signed, parsers as they are | Signed, moved, then withdrawn | Record and parsers moved, no signing line |
|---|---|---|---|---|---|
| `number_any + first_to_last_brace` | the tree | holds | holds | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_any t1_real_envelope=first_to_last_brace`; signed_on is not the date of the entry's heading |
| `number_any + object_first_then_text` | `envelope_object_first_then_text` | holds | refused: t1_real_envelope: signed as object_first_then_text and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_any t1_real_envelope=object_first_then_text`; signed_on is not the date of the entry's heading |
| `number_any + one_object_bare_or_fenced` | `envelope_one_object_bare_or_fenced` | holds | refused: t1_real_envelope: signed as one_object_bare_or_fenced and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_any t1_real_envelope=one_object_bare_or_fenced`; signed_on is not the date of the entry's heading |
| `number_any + one_bare_object` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: t1_real_envelope: signed as one_bare_object and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_any t1_real_envelope=one_bare_object`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |
| `number_plain + first_to_last_brace` | `amount_number_plain` | holds | refused: amount_type: signed as number_plain and the tree implements number_any | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_plain t1_real_envelope=first_to_last_brace`; signed_on is not the date of the entry's heading |
| `number_plain + object_first_then_text` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: amount_type: signed as number_plain and the tree implements number_any; t1_real_envelope: signed as object_first_then_text and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_plain t1_real_envelope=object_first_then_text`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |
| `number_plain + one_object_bare_or_fenced` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: amount_type: signed as number_plain and the tree implements number_any; t1_real_envelope: signed as one_object_bare_or_fenced and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_plain t1_real_envelope=one_object_bare_or_fenced`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |
| `number_plain + one_bare_object` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: amount_type: signed as number_plain and the tree implements number_any; t1_real_envelope: signed as one_bare_object and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=number_plain t1_real_envelope=one_bare_object`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |
| `string_only + first_to_last_brace` | `amount_string_only` | holds | refused: amount_type: signed as string_only and the tree implements number_any | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=string_only t1_real_envelope=first_to_last_brace`; signed_on is not the date of the entry's heading |
| `string_only + object_first_then_text` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: amount_type: signed as string_only and the tree implements number_any; t1_real_envelope: signed as object_first_then_text and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=string_only t1_real_envelope=object_first_then_text`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |
| `string_only + one_object_bare_or_fenced` | `string_only_and_one_object_bare_or_fenced` | holds | refused: amount_type: signed as string_only and the tree implements number_any; t1_real_envelope: signed as one_object_bare_or_fenced and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=string_only t1_real_envelope=one_object_bare_or_fenced`; signed_on is not the date of the entry's heading |
| `string_only + one_bare_object` | not walked | refused: no scenario of the rehearsal walks this pair of policies | refused: amount_type: signed as string_only and the tree implements number_any; t1_real_envelope: signed as one_bare_object and the tree implements first_to_last_brace | refused: the signature of D999 is withdrawn in DECISIONS.md; no scenario of the rehearsal walks this pair of policies | refused: D999 has no signing line of its own for these policies: `SIGNS-STRICT-JSON: D999 amount_type=string_only t1_real_envelope=one_bare_object`; signed_on is not the date of the entry's heading; no scenario of the rehearsal walks this pair of policies |

Signing lines written to mislead the reader (in memory; the entry does not exist):

| Probe | What it is | Reading | Withdrawn |
|---|---|---|---|
| `plain` | the line between blank lines in its entry | stands | no |
| `crlf` | the same text with Windows line ends | stands | no |
| `between_no_break_space_lines` | between two lines that hold only a no-break space | signs nothing | no |
| `trailing_space` | a space after the line | signs nothing | no |
| `trailing_no_break_space` | a no-break space after the line | signs nothing | no |
| `indented` | one space before the line | signs nothing | no |
| `list_item` | as a list item | signs nothing | no |
| `joined_to_text` | directly below a sentence | signs nothing | no |
| `in_a_fence` | inside a fence | signs nothing | no |
| `in_a_comment` | inside an HTML comment | signs nothing | no |
| `in_another_entry` | in an entry it does not name | signs nothing | no |
| `entry_headed_twice` | under an id that heads two entries | signs nothing | no |
| `twice` | twice in its entry | stands | no |
| `unknown_policy` | naming a policy the packet does not have | stands for another choice | no |
| `withdrawn_in_a_comment` | signed, and withdrawn inside an HTML comment | signs nothing | yes |

### 8. Paper, amendments, tests and sentences

Predicted: paper files holding a moved hash `paper/generated/tab-provenance.tex`; amendments carrying the fingerprint 3; pending rows 1040. Tests failing after every walk: `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`.

| Scenario | Paper files moved | Of them not predicted | Paper lines added | Amendment values moved | Of them not digests | Tests to change with the behaviour |
|---|---|---|---|---|---|---|
| `amount_number_plain` | 2 | `paper/generated/tab-evidence-matrix.tex` | 3 | 3 | 0 | 6 |
| `amount_string_only` | 2 | `paper/generated/tab-evidence-matrix.tex` | 3 | 3 | 0 | 8 |
| `envelope_object_first_then_text` | 2 | `paper/generated/tab-evidence-matrix.tex` | 3 | 3 | 0 | 2 |
| `envelope_one_object_bare_or_fenced` | 2 | `paper/generated/tab-evidence-matrix.tex` | 3 | 3 | 0 | 4 |
| `string_only_and_one_object_bare_or_fenced` | 2 | `paper/generated/tab-evidence-matrix.tex` | 3 | 3 | 0 | 12 |

Sentences a signature changes by hand (no copy has them):

| File | Words | Stops being true under |
|---|---|---|
| `CONTRACTS.md` | `or a finite JSON number` | `number_plain`, `string_only` |
| `CONTRACTS.md` | `from the first `{` to the last `}` of the text, with prose around it` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |
| `CONTRACTS.md` | `still takes an object with prose around it` | `one_object_bare_or_fenced`, `one_bare_object` |
| `ISSUES.md` | `the object is taken from inside surrounding prose` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |
| `src/contabench/harness/strict_json.py` | `a plain decimal string or a finite JSON number` | `number_plain`, `string_only` |
| `src/contabench/harness/api_runner.py` | `an amount that is not a plain decimal string or a` | `number_plain`, `string_only` |
| `src/contabench/eval/t1_real.py` | `prose around it is passed over` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |

### 9. Not shown

- one run of the rehearsal, on one machine and one interpreter; every restoration figure here is that run's
- the pairs the rehearsal did not walk have the source round trip and the in-memory readings only: no step, gate or test was run under them, and the signature gate refuses them
- the composition check rests on the one walked pair; that another pair is the union of its single walks is not shown
- the in-memory variant is the parser module alone; callers that import the module were not rebuilt around it
- the texts aimed at the variants were written by the author of this script after reading the variants; a difference on a text nobody wrote is not excluded
- the signing-line probes try the strict-parsing reader only; the closure-matrix reader of scripts/closure_matrix.py has another line and is not compared here
- the files predicted stale and not moved are stale after any signature until their own targets run; the statute-mutant and named-defect reports take hours and no copy ran them
- no model answer was collected or scored, and no withdrawn row was scored

<!-- END GENERATED: strict-json-decision-evidence -->
