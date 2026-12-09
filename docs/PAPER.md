# Paper scaffold and its gate

**Status: scaffold. There is no paper.** `paper/main.tex` is the frame a paper will be written
in. It prints what the committed artifacts support today, the deterministic floors, and a list
of what is not claimed. It reports no model result: the pilot is withdrawn (`DECISIONS.md`
D043) and `prereg-v1` is not tagged. Which paper is written, the temporal one or the fallback
of `docs/PAPER_OUTLINE_FALLBACK.md`, is the operator's decision and is not made here.
`DECISIONS.md` D084 records this infrastructure, D100 its second pass and D108 how the gate
reads a choice of paper once one is made; `ISSUES.md` issue 30 lists what is left open.

## How a number reaches the page

1. `data/paper/paper_values.json` names each value: a key, a registered claim, an artifact
   that claim's evidence names, a JSON pointer and a format. Tables name an artifact object and
   get one row per member, so a floor table cannot leave an arm out.
2. `scripts/paper.py build` reads the artifacts and writes `paper/generated/`; `make paper`
   reaches that builder through the fixed-point runner of `make ci-recording-followers`,
   which rebuilds the CI receipt first and repeats the complete pass until no output byte
   moves. The files written are
   the value macros, the status block, the argument table, the three floor tables, the two
   tables of the item-number channel (`results/number_only_floor.json`, claim
   `C-NUMBER-CHANNEL`), the submission-gate table, the freeze items that do not pass, the
   tables of open and of retired claims, the table of files read with the SHA-256 prefix and
   stated kind of each, the provenance table, and the reference list from
   `data/prior_art/registry.json`.
3. A hand-written source prints a value with the `cb` macro and the key, on a line that cites
   the value's claim with the `claim` macro.

Numbers are read as `Decimal` from the literal in the artifact and rounded half to even to the
places the specification states. Nothing else is computed. A value of the wrong type, a null
without a stated null text, or a pointer that does not resolve stops the build.

## What the gate fails on

`scripts/paper.py check` (`make paper-check`, and `tests/test_paper.py` inside `make test`):

| Failure | Check |
|---|---|
| A transcribed number | any number in a hand-written source or in a caption or header of the specification, by the claims gate's definition of a number, including one that starts a line; a quantity spelled as a word |
| A placeholder | the usual markers, a double question mark, a to-do macro |
| A stale figure | a generated file that is not byte for byte what the tree renders; a file in `paper/generated/` the builder does not write |
| A value without a claim | a key the specification does not define; a value on a line that does not cite its claim; a claim that is not `supported`, or is of class `pilot` or `confirmatory`; an artifact the claim's evidence does not name |
| A withdrawn or held-out source | an artifact under `data/withdrawn/`, under `results/llm_runs/` while the pilot is withdrawn, one that names or is a result on `test_frozen`, or one git does not track |
| A missing negative | the status block absent or after the first section; a floor table, the table of open claims or the provenance table not included; a required claim cited by no hand-written source |
| Untraceable content | a figure, a number-formatting macro, an input from outside `paper/`, a reference without a label, a citation outside the registry, a retired term |

Added by `DECISIONS.md` D100, all inside the same check:

| Failure | Check |
|---|---|
| A value set by hand | a definition or counter command in a hand-written source (only `paper/contabench.tex` defines a macro, and a value is defined only in `generated/values.tex`); `generated/values` included more than once or after another generated file |
| A file the gate does not read | any file under `paper/` that is not a text source or a generated file (a style, class, data or image file); a package or class outside the short list in `scripts/paper.py` |
| A numeral that is not ASCII | a full-width digit, a fraction or superscript character |
| Withdrawn-pilot contamination | a run name or model identifier of `data/manifests/pilot_withdrawal.json` in any paper text, hand-written or generated; a pointer into the manifest's list of runs; an artifact that is the summary of a model run under any path; a split field naming the held-out split anywhere in an artifact; an artifact that is a link or leaves the tree |
| An argument step marked by hand | `tab-argument` is rendered from `/argument` of the specification and the register: a step stands only when every claim it names is `supported`; a step with no claim, an unknown claim, a typed number or a retired term fails |
| A choice of paper made by fiat | `/submission/paper_choice` other than null without a `/submission/decision` that is an entry of `DECISIONS.md` and makes that choice (D108, next section) |

## Recording the choice of paper

No choice is recorded, and nothing in the tree records one. When the operator decides, the
decision is a dated entry of `DECISIONS.md` that carries one line of its own, with the entry's
id and the choice in place of the two bracketed words:

```
RECORDS-PAPER-CHOICE: <entry id> <temporal or fallback>
```

and `/submission` of `data/paper/paper_values.json` is set to that choice and that id. Then
`make paper` rewrites the status block and the gate table. `make paper-choice-check` prints
what the log records, line by line, and whether the specification says the same; it passes
with no choice made and makes none.

`scripts/paper_choice.py` reads the log (D108). Both gates use it: the scaffold gate because
the status block prints the choice, the submission gate in its first row. The choice stands
only when all of these hold.

| Condition | What fails |
|---|---|
| The entry named makes the choice | an entry that exists and carries no recording line; a line for the other choice; lines for both choices |
| The line is the entry's own, on the page | a line in a sentence, a block quote, a fenced block, an HTML comment or an open HTML element; an indented line; a line that continues a paragraph or is continued; a bold label other than `**Paper choice:**`; a line that names another entry or stands before the first entry; a choice or an id not written in plain ASCII |
| The entry is one dated entry | an id that heads more than one entry; a date that is not a date; a `## ` line inside the entry that is not an entry heading |
| The entry does not deny it | a heading that says no choice is made, as D100's does |
| Nothing withdraws it | a line `WITHDRAWS-PAPER-CHOICE: <entry id> <choice>` anywhere in the file, and also any line that carries that marker followed by the id, hidden or quoted; a withdrawn choice is not restored by writing the line again |
| Nothing contradicts it | another entry with a recording line that is not withdrawn, for the same choice or the other; the specification null while an entry's choice stands; a key written more than once in one object of the specification |

To change the choice: a new entry that withdraws the old one by its id and carries its own
recording line, and the specification names the new entry. The page rules are those of the
`test_frozen` authorization line (`src/contabench/frozen.py`, D076 and D094), read by the same
code. They differ on purpose in one direction: a recording line is read strictly and a
withdrawal loosely, so that a doubt never leaves a choice standing.

`make paper-pdf` compiles a copy outside the tree with `pdflatex` and fails on any LaTeX
error, undefined value, unresolved reference or citation, or a line that overflows its box by
more than a point. `make test` runs the same compilation when `pdflatex` is on the path and
skips that one test when it is not; hosted CI installs no LaTeX, so there the compilation is
not run and the static gate is what holds. No PDF is committed.

## Measurement files that may not be printed from (D301)

`data/paper/measurement_evidence_standing.json` is hand-written and carries no number. Each row
names a committed measurement file by path and SHA-256 as `unreproduced` or `withdrawn`, with the
dated entry that says why. While the tree holds those bytes, `scripts/measurement_standing.py`
holds the file and every file that quotes its SHA-256: `make paper-check` refuses a value, table,
scope row, operator record, reproduction clause or supported claim read from a held file, and a
negative-result row that reads one is printed as `withheld`, with no count, list or verdict. A
missing or malformed record fails the gate, and a row leaves only by `lapsed_by` naming the entry
that says the bytes left the tree (`tests/test_measurement_standing.py`). A file with no row is
not thereby reproduced.

## Roadmap tables (D133)

`data/paper/paper_roadmap.json` is hand-written and carries no number. `scripts/paper_roadmap.py`
reads the state of each row from the committed file the row names; `scripts/paper.py` builds and
gates the tables with the rest (`tests/test_paper_roadmap.py`).

| Table | Rows | Read from | The gate fails when |
|---|---|---|---|
| `tab-evidence-matrix` | every registered claim | `data/claims/claims.json`, the digest of each evidence file | the table is stale |
| `tab-negative-results` | `/negative_results` | the artifact and pointer of the row, or a path that must be absent; a `superseded` row also reads its provenance artifact | the file stops saying so; the row names no existing entry or issue; the withdrawal is not a row; adoption provenance is missing, drifted or blurred |
| `tab-operator-open` | `/operator_records` | the record's pointer | the record no longer holds its open value and no existing entry is named; a record with status `unsigned` or `not_enrolled` is not a row; the choice of paper is not a row; an open value is not null or one of those statuses |
| `tab-closure-open` | every gate that is not closed | `data/manifests/closure_matrix.json` | the table is stale |
| `tab-missing-experiments` | `/experiments` | the claims register and the closure matrix | a row names a supported or retired claim or a closed gate; its `produces` path exists; an open claim, or an open gate of kind `evidence` or `external`, is named by no row |
| `tab-reproducibility` | `/reproduction` | the `Makefile`; one file per failure clause | a target is not in the `Makefile`; a step of `validate` has no row; the row types whether it is a step or fails; a failure clause no longer holds |
| `tab-scope` | `/scope` | the artifact and pointer of the row | the claim is not supported; the pointer holds null or not the stated value |

Every row's text is held to the rule for hand-written sources: no number, no number word, no
placeholder. A row reads no file under the withdrawn pilot, no summary of a model run and
nothing that names the held-out split. A `null_text` of the value specification that is blank,
a dash or a zero is refused, so a null is printed in words.

A negative row of kind `superseded` cannot leave the provenance of the replacement evidence to
its sentence. The kind of the schema is `adopted_statute_mutant_run`: a versioned schema, exact keys and fixed pointers,
no ignored key or redirected pointer;
the adoption artifact must name the same report path and bytes the row reads; the run must be
recorded as clean and its commit as present. The strong schema is limited to the byte-identity
classes, with `identical` requiring an empty differing-file list and
`identical_but_for_files_never_run` requiring that every differing hashed file be one the mutant
run left out as a whole. Where git can answer, the run commit must be an ancestor of the head commit of the checkout
and not that head commit. Hand-written text that asserts the place of the run or byte
identity is refused; the table generates those facts and the narrow scope of support from the
adoption record instead. When integration has made that strong reading false, a separate
kills-supported schema may be used: it never claims byte identity, requires the differing files
that defeat it, and renders that killed rows are supported only through tests still standing
while survivors are not reverified on this tree. It does not widen the supported claim beyond
the planted rows of the original run.

An operator record that changes is not a failure to repair by editing the row. The row's
`decided_by` names the dated entry in which the operator decides; the choice of paper reads it
from `/submission/decision`, which the gate of D108 holds to the recording line. Never write
that entry, sign a record or respell an open value for the operator.

What these tables do not establish: outside the machine-checked provenance schema above, that a
row's sentence says what its file means; that every negative result has a row; that a command
with no failure clause passes; that the experiments listed are the ones the operator will run.
A row is added by hand when a new negative result, operator record or missing experiment has a
committed file to be read from.

## Two gates, kept apart

**The scaffold gate** is everything above: `scripts/paper.py check`, `make paper-check`,
`tests/test_paper.py`, a step of `make validate`. It says that the scaffold prints nothing the
artifacts do not carry. It reads no submission condition and says nothing about readiness.

**The submission gate** is `scripts/paper.py check --submission`
(`make paper-submission-check`). It is not a step of `validate` and it fails today. It reports,
in order: the scaffold gate under its own name (and nothing else while that fails); the rows of
`submission_conditions` that do not hold, each with its stage; and the conditions decided in
the clone. A manual checklist item counts as not holding, because no file says it does.

| Stage | Condition | Read from |
|---|---|---|
| operator decision | a choice of paper is recorded, and the entry named makes it and is neither withdrawn nor contradicted | `data/paper/paper_values.json` `/submission`, `DECISIONS.md` |
| before tag | the pilot is not withdrawn; the checklist reads ready to tag; every `before_tag` item passes | `data/manifests/pilot_withdrawal.json`, `data/manifests/freeze_readiness.json` |
| before run | every `before_run` item passes | `data/manifests/freeze_readiness.json` |
| before paper | every `before_paper` item passes; the claims each candidate paper needs are `supported` and, for the fallback, every outline slot is met | `data/manifests/freeze_readiness.json`, `data/claims/claims.json`, `data/paper/fallback_outline.json` |
| run time | the tag exists in the clone; every file the paper reads is tracked and unmodified; the document compiles with no warning this gate reads (a missing engine fails here) | git, `pdflatex` |

The rows read from files are printed in the document as the generated table `tab-gates`, so the
scaffold carries its own distance from a submission and goes stale when that distance changes.
The run-time rows are named there and not evaluated, since they differ between machines.
Passing the submission gate is necessary and not sufficient: it does not read the paper.

## What the gate does not establish

- That a sentence says what its artifact means. It checks the value and the claim on the line.
- Quantities written as "one", "first", "second", "a pair", "most" or "none".
- Anything about the macro file beyond the same text rules; it is short and is read by eye.
- That the layout is fit to print. The compilation fails on an overflowing line; floats drift
  from their paragraphs and underfull lines are not read.
- That a claim is the right support for the argument step that names it, or that the claims
  listed under `/submission/choices` are the ones each paper needs. Both lists are hand-made
  (D100) and are the operator's to correct.
- That the entry named in `/submission/decision` is right, is the operator's, or says in its
  prose what its line says. The gate reads the recording and withdrawing lines and the entry's
  heading (D108); a paragraph that argues against the line is not read. `tests/test_paper.py`
  and `tests/test_paper_choice.py` hold the committed choice to null until they are changed.
- That a recorded choice is the paper in `paper/`. The choice selects which claims and outline
  slots the submission gate asks for; it does not read the sections.
- A run or model of the withdrawn pilot named by a paraphrase. The check matches the
  identifiers the withdrawal manifest lists.
- T1-Real has no registered claim, so its rows cannot be printed until one is registered.
- A figure. There is no figure generator; the gate refuses a graphic until one exists.

## Adding to the scaffold

A new value: register or reuse a `supported` claim whose evidence names the artifact, add the
entry to the specification, use it, run `make paper-infra`. A model-arm value: not through the
specification. It needs a committed summary that `make replay` rebuilds, the pilot no longer
withdrawn, and a dated `DECISIONS.md` entry that changes `MODEL_ARM_CLASSES` handling in
`scripts/paper.py`; floors stay beside it.
