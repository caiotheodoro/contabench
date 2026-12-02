# Re-scoring from raw rows, for a party outside the project

**Status: no outside party has run this** [C-OUTSIDE-RESCORE]. A report with `rehearsal` true
is a run by the project and shows only that the harness works.

## What it shows and what it does not

`scripts/outside_rescore.py` exports one commit with `git archive`, so only committed files are
read, and in that export:

- rebuilds every result artifact from the committed raw rows and compares bytes, then compares
  the receipt it writes with the committed receipt;
- regenerates the development and calibration gold and compares the hashes;
- removes one raw row, and separately changes one digit of one result, and requires the rebuild
  to fail each time;
- checks a revealed seed commitment, when one is committed (`docs/FREEZE.md`).

It calls no model, reads no key and does not generate `test_frozen`.

A pass shows that the committed rows, run through the committed code, give the committed
results on the machine that ran it. It does not show that the rows are what a provider
returned, that the gold is right, or that the scorer is right: the rebuild uses the project's
own scorer. An independent scorer is not part of this harness.

## How to run it

```bash
git clone <repository> && cd contabench
git checkout <commit or tag>
uv sync --locked --extra dev
.venv/bin/python scripts/outside_rescore.py --party "<name, affiliation>" \
    --out data/reproductions/<name>.json
```

The command exits non-zero unless every step passes and every applicable planted change is
caught. Send the report file as written, including a failing one. The report records the
commit, the tree hash, the interpreter, the platform, the installed package versions and the
hash of every rebuilt artifact.

## What the project does with a report

It is committed unchanged under `data/reproductions/`. `tests/test_outside_rescore.py` checks
that each committed report is well-formed and that its verdict follows from its own rows. The
freeze checklist counts only reports with `rehearsal` false.
