# Paper scaffold and its gate

**Status: scaffold. There is no paper.** `paper/main.tex` is the frame a paper will be written
in. It prints what the committed artifacts support today, the deterministic floors, and a list
of what is not claimed. It reports no model result: the pilot is withdrawn (`DECISIONS.md`
D043) and `prereg-v1` is not tagged. Which paper is written, the temporal one or the fallback
of `docs/PAPER_OUTLINE_FALLBACK.md`, is the operator's decision and is not made here.
`DECISIONS.md` D084 records this infrastructure and D088 its second pass; `ISSUES.md` issue 30 lists what is left open.

## How a number reaches the page

1. `data/paper/paper_values.json` names each value: a key, a registered claim, an artifact
   that claim's evidence names, a JSON pointer and a format. Tables name an artifact object and
   get one row per member, so a floor table cannot leave an arm out.
2. `scripts/paper.py build` (`make paper`) reads the artifacts and writes `paper/generated/`:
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

Added by `DECISIONS.md` D088, all inside the same check:

| Failure | Check |
|---|---|
| A value set by hand | a definition or counter command in a hand-written source (only `paper/contabench.tex` defines a macro, and a value is defined only in `generated/values.tex`); `generated/values` included more than once or after another generated file |
| A file the gate does not read | any file under `paper/` that is not a text source or a generated file (a style, class, data or image file); a package or class outside the short list in `scripts/paper.py` |
| A numeral that is not ASCII | a full-width digit, a fraction or superscript character |
| Withdrawn-pilot contamination | a run name or model identifier of `data/manifests/pilot_withdrawal.json` in any paper text, hand-written or generated; a pointer into the manifest's list of runs; an artifact that is the summary of a model run under any path; a split field naming the held-out split anywhere in an artifact; an artifact that is a link or leaves the tree |
| An argument step marked by hand | `tab-argument` is rendered from `/argument` of the specification and the register: a step stands only when every claim it names is `supported`; a step with no claim, an unknown claim, a typed number or a retired term fails |
| A choice of paper made by fiat | `/submission/paper_choice` other than null without a `/submission/decision` that is an entry of `DECISIONS.md` |

`make paper-pdf` compiles a copy outside the tree with `pdflatex` and fails on any LaTeX
error, undefined value, unresolved reference or citation, or a line that overflows its box by
more than a point. `make test` runs the same compilation when `pdflatex` is on the path and
skips that one test when it is not; hosted CI installs no LaTeX, so there the compilation is
not run and the static gate is what holds. No PDF is committed.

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
| operator decision | a choice of paper is recorded with its entry | `data/paper/paper_values.json` `/submission` |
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
  (D088) and are the operator's to correct.
- That an entry named in `/submission/decision` makes the choice. The gate checks the entry
  exists; `tests/test_paper.py` holds the committed choice to null until the test is changed.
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
