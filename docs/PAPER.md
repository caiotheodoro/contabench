# Paper scaffold and its gate

**Status: scaffold. There is no paper.** `paper/main.tex` is the frame a paper will be written
in. It prints what the committed artifacts support today, the deterministic floors, and a list
of what is not claimed. It reports no model result: the pilot is withdrawn (`DECISIONS.md`
D043) and `prereg-v1` is not tagged. Which paper is written, the temporal one or the fallback
of `docs/PAPER_OUTLINE_FALLBACK.md`, is the operator's decision and is not made here.
`DECISIONS.md` D084 records this infrastructure; `ISSUES.md` issue 27 lists what it leaves open.

## How a number reaches the page

1. `data/paper/paper_values.json` names each value: a key, a registered claim, an artifact
   that claim's evidence names, a JSON pointer and a format. Tables name an artifact object and
   get one row per member, so a floor table cannot leave an arm out.
2. `scripts/paper.py build` (`make paper`) reads the artifacts and writes `paper/generated/`:
   the value macros, the status block, the three floor tables, the table of open and retired
   claims, the provenance table with the SHA-256 prefix of every artifact read, and the
   reference list from `data/prior_art/registry.json`.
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

`make paper-pdf` compiles a copy outside the tree with `pdflatex` and fails on any LaTeX
error, undefined value, unresolved reference or citation. `make test` runs the same
compilation when `pdflatex` is on the path and skips that one test when it is not; hosted CI
installs no LaTeX, so there the compilation is not run and the static gate is what holds.
`make paper-submission-check` lists why the scaffold cannot be submitted and fails while the
pilot is withdrawn or any freeze item does not pass. No PDF is committed.

## What the gate does not establish

- That a sentence says what its artifact means. It checks the value and the claim on the line.
- Quantities written as "one", "first", "second", "a pair", "most" or "none".
- Anything about the macro file beyond the same text rules; it is short and is read by eye.
- That the layout is fit to print. Wide cells overflow and nothing checks it.
- T1-Real has no registered claim, so its rows cannot be printed until one is registered.
- A figure. There is no figure generator; the gate refuses a graphic until one exists.

## Adding to the scaffold

A new value: register or reuse a `supported` claim whose evidence names the artifact, add the
entry to the specification, use it, run `make paper-infra`. A model-arm value: not through the
specification. It needs a committed summary that `make replay` rebuilds, the pilot no longer
withdrawn, and a dated `DECISIONS.md` entry that changes `MODEL_ARM_CLASSES` handling in
`scripts/paper.py`; floors stay beside it.
