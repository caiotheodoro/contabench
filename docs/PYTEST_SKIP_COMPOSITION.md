# Pytest skip composition: local/hosted boundary

Machine-readable source: `data/testing/pytest_skip_composition.json`. Its
`xunit_skip_source_inventory` is a complete file-level inventory of top-level Python files under
`tests/` containing a pytest skip/importorskip/skipif/xfail construct (including the shared
`tests/history.py` control), with only `tests/test_paper.py` classified as
different between the wave-19 local and hosted reference environments. Runtime audit:
`scripts/pytest_skip_composition.py`, wired into `make test` immediately after the exact
node-coverage audit. It defaults on (`PYTEST_SKIP_AUDIT ?= 1`). The segmented-validation
collection-only preflight is not test execution and writes no testcase rows; only that internal
preflight sets `PYTEST_SKIP_AUDIT=0`. Executed segment reports still get the audit.

This document is only about pytest execution composition at wave-19 commit
`1257559e6af5d17e06a54602ce47bcb8892dacba` and the boundary mechanism added in this lane. It is
not closure evidence, production evidence, paper evidence, recursive-CI completion,
statute/named-defect measurement completion, professional or legal approval, or an owner or
operator decision.

## What the count means

`pytest-exact-coverage: ... skipped=N` is an **xunit skipped-element count**. The reader counts
every JUnit `<testcase>` carrying a `<skipped>` element. Pytest writes both of these in that
form:

- ordinary `pytest.skip` rows, such as an absent raw cache; and
- strict `pytest.xfail` rows, such as the two pinned D125 malformed-date cases.

Consequently `skipped=N` is not solely a count of `pytest.skip` calls, and the exact-coverage
audit by itself does not say which assertions did not run. The skip-composition audit now reads
the same JUnit report and refuses:

- a node id not listed in `runtime_allowances`;
- a listed row whose environmental or tree-state condition does not hold;
- a changed xunit type (`pytest.skip` versus `pytest.xfail`); or
- a changed skip/xfail reason.

The allowances are not quotas. If a raw cache or `pdflatex` is present, the corresponding test
must run and pass; validation does not prefer the skip.

## The wave-19 compositions

The authoritative wave-19 verifier reported the same collected, reported and distinct counts in
both environments: 3,687. Its completed local run had 10 xunit-skipped elements; each hosted
interpreter job had 11. The committed artifact pins the rows. Grouped, the common local rows are:

| Group | Rows | Boundary |
|---|---:|---|
| absent raw statute/TIPI caches | 4 | clean checkouts do not commit the fetched raw pages/files |
| recollection inventory no longer on its engine fingerprint | 4 | tree-state boundary, identical locally and hosted |
| strict D125 review-date xfails | 2 | pinned strict xfails, counted by xunit as skipped elements |

That accounts for all 10 local xunit-skipped elements. The hosted shape has those same 10 rows
plus exactly one ordinary skip:

`tests/test_paper.py::test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler`

with xunit type `pytest.skip` and reason `no LaTeX engine on PATH`.

`tests/history.py` is a separate inventory boundary with no row in these two reference shapes:
tests whose required commit ancestry is missing call it. A shallow local clone may ordinary-skip
there; CI checks out full history and the helper fails instead of skipping. The shared local clone
and the hosted checkout both had the required ancestry in the wave-19 observations, so the helper
does not explain the 10-versus-11 delta, but the artifact inventories it so a future skip cannot
hide behind an unclassified file.

## Why that is the extra hosted row

The local shared machine has `pdflatex` at `/usr/bin/pdflatex`, so the paper compile test runs.
The wave-19 hosted runner was `ubuntu-24.04` image `20261129.29.1`; its included-software index
has no TeX/LaTeX/`pdflatex` entry, and the validate workflow installs no TeX package. The other
eight ordinary skips are raw-cache or recollection tree-state rows common to the two shapes, the
remaining two common rows are strict xfails, and the hosted/local count delta is exactly one.
That pins the extra row to the conditional `pdflatex` skip.

Evidence boundary: the original wave-19 hosted logs printed only the count, not the row names.
The identification above is an exact deduction from the count delta, the static conditional-skip
inventory, the local PATH, the hosted runner-image index and the workflow. It is not a fabricated
direct log quotation. The workflow now prints a machine-readable `pdflatex_path` fact before
installation, and the composition audit prints every skipped node id and reason at the end of a
green `make test`; later hosted logs therefore carry direct row-level evidence rather than this
inference alone.

## Local versus hosted responsibility

- **Local full checkout on this shared machine:** raw caches absent, `pdflatex` present,
  recollection engine fingerprint moved. Expected reference shape: 10 xunit-skipped elements —
  8 ordinary skips and 2 strict xfails.
- **Hosted `ubuntu-24.04` full-history checkout:** raw caches absent, `pdflatex` absent unless
  the runner image changes, recollection engine fingerprint moved. Expected wave-19 reference
  shape: 11 xunit-skipped elements — 9 ordinary skips and the same 2 strict xfails.
- **Either environment, after any machine/image change:** the count may legitimately move only
  through a committed allowance whose condition moved. Any unlisted skip, wrong condition, wrong
  type or wrong reason is a validation failure.

Nothing here weakens the exact node-multiset audit. It adds a second audit over rows that the
first audit already requires to be reported exactly once.
