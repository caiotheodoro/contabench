# Hostile audit of the wave-2 integrated head

Base: `791d349` (D071). Recorded in `DECISIONS.md` D072 and `ISSUES.md` 22, 25, 27, 28 and 29. Read after
the wave-2 verifier's report, which found the branch fit as an integration branch and not ready
to tag `prereg-v1` or to run `test_frozen`. This audit does not change that verdict.

Changed: `src/contabench/frozen.py`, `src/contabench/audit/replay.py`, their tests, one
test file of the Simples engine (tests only; the engine is unchanged), two
sentences of `CONTRACTS.md`, and the files that carry the engine fingerprint. No rule, schema,
generator, prompt, gold, result or statute file was changed. No item hash and no gold hash
moved. The four files bound to the RFB receipt were read and not changed. `test_frozen` was not
generated. No model was called. `make validate` was not run (shared machine, by instruction);
the commands run are in D072.

Two kinds of statement are kept apart, as in `docs/ADVERSARIAL_AUDIT.md`:

- **Checked here:** against code, a run of the code, or a committed file.
- **Reading:** the auditor's reading with no primary text consulted. A lead only.

## 1. A sentence that mentions the `test_frozen` authorization line granted the access (fixed)

Checked here. `contabench.frozen.authorizations` searched each entry for
`^.*AUTHORIZES-TEST-FROZEN-ACCESS: <id> <purpose>\b`. The leading `.*` and the trailing word
boundary let any line that contains the text grant. Run against the wave-2 head, each of these,
written inside entry `D0NN` with its own id, issued an access:

- a negation: "This entry does not carry `AUTHORIZES-…: D0NN leak_probe` and grants nothing";
- a reversal clause that says which line to add;
- a block quotation of the line;
- the line followed by `-not-yet`, or by any text after a space.

D058 says the guard "prevents an access nobody decided on". An entry that decides against an
access, in the words a careful author would use, was read as deciding for it. The tests of D058
covered a placeholder id, another id and a purpose with a `_` suffix; none covered a sentence
with the entry's own id.

No committed entry was affected: `authorizations` returns nothing on `DECISIONS.md` before and
after, and a test now holds that.

Fix: the line must be the whole line. A list dash, the label `**Access:**` and one pair of
backticks may surround it, which are the forms the D058 tests and `ISSUES.md` 22 use.
`tests/test_leak_probe_protocol.py::test_a_sentence_that_mentions_the_authorization_line_grants_nothing`
fails on the old expression for every case above.

Left open, not decided here (`ISSUES.md` 22):

- A grant cannot be withdrawn. A later entry that revokes an earlier one changes nothing; the
  earlier entry still grants, and `DECISIONS.md` is append-only.
- A grant is not spent. The same line authorizes any number of builds for its purpose; the
  access log records probes only.
- When two headings carry one id, the first is read and the second ignored.
- `FrozenAccess` can be constructed by passing the module's private token. D058 says the guard
  is not secrecy; this is the same point for code.

## 2. Replay did not re-derive the T1-Real rows; `--write` rebuilt a summary from an edited row (fixed)

Checked here. `CONTRACTS.md` §4 said replay "re-derives the scored fields of every row of every
arm from `raw_text` and fails on a difference". D067 implemented that for `results/llm_runs`.
The only committed model answers are the three files of `results/t1_real`, and for them
`eval/t1_real.py::run` serves a stored row when its prompt hash matches and never reads
`raw_text` again; `audit/replay.py::_rebuild_t1_real` added no check.

Run on a copy of the wave-2 head: the stored `predicted_ncm_8` of one row was replaced, with its
`raw_text` left alone. `replay --write` reported the summary `rewritten` from the edited code,
and the next plain replay passed. On the committed tree an edit of this kind without a rewrite
fails as `differs`, and the receipt binds the row file's hash, so the hole was in the path that
regenerates, which is the path `make manifests` takes.

Fix: `_check_t1_real_rows` compares every line of the row file, superseded ones included, with
`parse_ncm` of its own text and raises before anything is scored or written.
`tests/test_replay.py::test_an_edited_t1_real_row_is_refused_and_write_does_not_score_it`.

What the check found on the committed rows: nothing. Every row of the three files equals the
parse of its text, so no T1-Real figure moves and the three summaries rebuild to the same bytes.

What it does not do: `parse_ncm` is the non-strict reader of `ISSUES.md` 25 (first-to-last brace
search, digits extracted, `bool()` of `abstain`). The check holds the rows to that reader, not
to Guard G-e. On the committed rows the difference was looked for and not found: `strict_json`
refuses none of the objects, `ncm_8` is always a string of eight digits with nothing stripped,
and `abstain` is always a boolean. In one of the three files some answers carry the object
inside other text, which the brace search accepts and the strict reader of the arms would
refuse. That count is in no committed artifact and is not quoted.

## 3. `fields` comparison does more than D010 says, and reads a JSON float wrongly (not fixed)

Checked here. D010 says `fields_accuracy` "normalises dots, case and list order only".
`eval/loss.py::_norm_field` also strips hyphens and outer blanks, reads the strings `true` and
`false` in any case as booleans, and compares a number by its `str`. Two consequences, run:

- the string `"true"` equals the boolean `true`, while `abstain` and `confidence` refuse a
  value of the wrong type (D050, D067);
- a JSON float loses its point: `1.0` compares equal to the string `10`, and `5.0` does not
  equal `5`.

No amount passes through it. The fields compared are codes, two booleans, one integer and one
list (`generators/suite.py::TARGET_FIELDS`). The same function scores a reviewer's fields in
`validators/review_score.py`. Not changed: it is the scorer, a change can move a figure, and
which of the equivalences are wanted is a choice to make before the tag (`ISSUES.md` 27).

## 4. The claims gate does not see some ways of writing a number (not fixed)

Checked here. `audit/claims_gate.py::document_problems` was given single lines with no claim
cited, against an empty register. A line that passes is one where a figure could stand in a
gated document with no evidence behind it. These passed:

- a count between 1900 and 2099 written as four digits ("passed 2026 tests", "1987 of 2050"):
  the year mask removes it;
- a number glued to a colon before it ("accuracy:95%"), or to a letter, a hyphen or a slash
  after it ("60k", "3x", "1e6", "12-point", "95/100");
- a number after the words item, section, gate or wave ("item 910");
- a number that opens a line and is followed by a space, read as list numbering;
- a number spelled in words.

These were flagged, as intended: "95%" and "0.95" in running text, "n=60", "R$150", "≈95%",
"<5%", and "910 items".

The six gated documents were searched with a coarse pattern for the first four forms. The only
hits were two DOIs. No ungated measurement was found; the search was a pattern and not a
reading of the documents. `scripts/claims_mutation.py` plants a wrong value where the gate
already reads one, so it does not measure this.

Not changed: narrowing the masks changes which lines of six documents fail, and the choice of
what counts as a year or a reference is the gate's contract (`ISSUES.md` 28).

## 5. A JSON number as an amount (measured, already open as `ISSUES.md` 25)

Checked here. `harness/strict_json.py::amount` refuses the string `"1E2"` and reads the JSON
number `1E2` as 100.0. A JSON number with more digits than a float holds is changed without a
refusal (`12345678901234567.89` is read as 12345678901234568). `1e400` is refused. Issue 25
already says a JSON number is read through the float's text and leaves the amount type to a
decision before the tag; these are two more cases for that decision, not a new finding. Not
changed here.

## 6. Two edges of the Simples engine where the code decides and no entry does (not fixed)

Checked here, as behaviour of `rules/simples.py::evaluate_simples`; which behaviour the law
asks for is a reading, and no primary text was consulted.

- **Fator R at the threshold.** For an established firm the engine rounds payroll over revenue
  to six places (`q_rate`, half-up) and then compares the rounded value with the threshold. A
  ratio just under the threshold that rounds up to it is placed in Anexo III. The
  start-of-activity branch of the same function compares the ratio before rounding. The two
  branches of one function disagree on the same question. Reading: LC 123 art. 18 § 5º-J
  states the comparison on the ratio and names no rounding.
- **Revenue above the limit.** `CEILING_BRL` is defined and the engine never reads it. `_select_band` gives
  the last bracket to any RBT12 above the last upper bound, so a firm above the limit of the
  regime is priced with the sixth bracket's formula, with no proof step and no refusal.
  Elsewhere the engine raises on what it does not model (monofásico from 2027, a disputed
  bracket, withheld ISS with no ISS share). Reading: above the limit LC 123 has its own rules
  (art. 18 §§ 16 and 16-A, exclusion under art. 30), none of which the engine implements.
- **An established firm with no revenue in the window** gets a factor of zero and Anexo V; the
  start branch applies the fixed values of Res. CGSN 140 art. 26 § 7º. Reading only; whether
  that paragraph reaches an established firm was not checked.

Reach, measured by generating `dev` and `val_cal` in full: no T3 item has an RBT12 above the
limit, and on every item that takes the established-firm Fator R step the rounded and the
unrounded comparison choose the same annex (the generator plants the ratio well away from the
threshold). So no gold value of either split depends on either edge.
`tests/test_simples_official_examples.py::test_no_gold_sits_on_the_two_open_simples_edges`
holds that, without saying which behaviour is right, and
`test_the_two_open_simples_edges_are_as_issue_29_describes` records the present behaviour so
the issue cannot go stale unnoticed. `test_frozen` was not built, so nothing is known about it
from this; the generator is the same code, which is an argument and not a measurement.

Also noted, as wording: the T3 target sentence calls `primary_tax_brl` the "total devido no mês
de apuração" and defines it as the DAS plus the employer contribution outside it. On the
sublimit items the engine's own proof step says ICMS or ISS is collected outside the DAS; that
amount is not in the target and the facts carry no rate to compute it. The definition in the
sentence is what is scored, so gold is consistent with the prompt; "total" is wider than what
is computed (`ISSUES.md` 29).

Not changed: `rules/simples.py` is the oracle. Choosing the comparison, or refusing a revenue
above the limit, is a statement about the law and belongs in an entry with the primary text
beside it.

## 7. Looked for and not found

Checked here unless marked.

- **T5 planted "rate below the floor" on the three subitems D064 excepts.** The generator
  plants the low rate on any service. `rules/fiscal_coding.py::audit_nfse_document` reports
  `ISS_BELOW_2PCT_FLOOR` only when the service has no `floor_exception`, and otherwise
  `WRONG_ISS_RATE_OR_AMOUNT`. Gold follows the engine. No finding.
- **Withholding flags of the ISS catalog** against the list of LC 116 art. 6º § 2º II. Reading.
  No finding beyond A1 and A2 of `docs/ADVERSARIAL_AUDIT.md`, which stand.
- **Year boundaries of the transition** (`rules/ec132_calendar.py`, all of
  `rules/transition.py`, read and not changed). Read for off-by-one years in the step factors,
  the 2026, 2027 to 2028, 2029 to 2032 and 2033 branches, and the calendar zeros of
  `transition_component_violations`. No finding. Whether each branch is the law was not checked
  against a primary text here; the conventions `CONTRACTS.md` §3 declares stand as declared.
  `rules/simples.py` is §6.
- **Dated IPI lookup** (`rules/tipi.py`). Both ends of a row's validity and of the checked
  window are inclusive, and two rows in force on one date raise. No finding.
- **Rounding.** `q_brl` is half-up and `q_fiscal`, `q_aliq_pp` are half-even, as D004 says; the
  CBS, IBS and Imposto Seletivo amounts use the latter. The rates and intervals of
  `eval/loss.py` are binary floats rounded for display; no tax amount passes through one.
- **Strict reader of the arms** (`harness/strict_json.py`, `api_runner.py`). No finding beyond
  `ISSUES.md` 25.

## 8. What this audit did not reach

`analysis/selective.py` (D068), `analysis/confirmatory.py`, the register side of
`audit/claims_gate.py` (only `document_problems` was probed), `harness/arm_checks.py` beyond the
single-call path, `rehearsal/`, the review workflow (D065), `scripts/ci_receipt.py`,
`rules/simples_annexes.py`, `rules/tables.py`. Nothing is claimed for them. No statute was compared with
a primary text in this audit.

The findings of earlier audits are not repeated: A1 to A7 (`docs/ADVERSARIAL_AUDIT.md`), the
item-number channel (`ISSUES.md` 26), the prompt naming its split (19), the stale G-b evidence
and the unguarded family generators (22), the stale statute-mutant report (21). All stand.
