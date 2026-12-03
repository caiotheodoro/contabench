# Evidence matrix: what each claim rests on

Generated tables over the claim register (`data/claims/claims.json`), the prior-art sources and
registry (`data/prior_art/`) and the planted-number report
(`data/manifests/claims_gate_mutation.json`). `scripts/build_evidence_matrix.py` rewrites the
blocks; `tests/test_evidence_matrix.py` fails when one is stale. Nothing here is a result, and
no row is evidence that a claim is true: a row says what kind of evidence is registered and
whether a machine reads it.

## How to read it

- **Values read from artifacts** are entries the claims gate resolves at check time, so a
  changed artifact changes the document or fails the gate. **Files named without a value** are
  only checked to exist.
- **Read depth** is the depth recorded in `data/prior_art/sources.json`. A work read as an
  abstract supports a statement about what its abstract says and nothing more.
- **Zero-hit queries** are the recorded arXiv API queries behind a statement of absence. They
  bound what was searched; they are not a systematic review (`docs/SURVEY.md`, "Limits of the
  evidence").
- **Planted wrong value** says whether changing a numeric value of the claim, or citing the true
  value without the claim, fails the gate (`make claims-mutation`).

## Claims by kind of evidence

<!-- BEGIN GENERATED: claim-evidence-matrix -->
| Claim | Class | Status | Values read from artifacts | Files named without a value | Prior art (read depth) | Zero-hit queries | Planted wrong value | Cited in | Missing for `supported` |
|---|---|---|---:|---:|---|---:|---|---|---|
| C-RFB-AGREE | validation | supported | 4 | 1 | none | 0 | caught | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `paper/main.tex` | nothing |
| C-RFB-NEGCTRL | validation | supported | 2 | 0 | none | 0 | caught | `docs/SURVEY.md`, `paper/main.tex` | nothing |
| C-GOLD-COVERAGE | limitation | supported | 2 | 1 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `paper/main.tex` | nothing |
| C-GOLD-REVIEW | validation | open | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `paper/main.tex` | wave 3 gates; no reviewer engaged |
| C-TRAJECTORIES | construct | supported | 2 | 2 | none | 0 | caught | `docs/SURVEY.md`, `paper/main.tex` | nothing |
| C-ENDPOINT-DIRECTIONAL | construct | open | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `paper/main.tex` | wave 1 scripted-policy test; no-go criterion NG2 |
| C-FLOORS | negative | supported | 3 | 0 | none | 0 | caught | `docs/SURVEY.md`, `docs/CLAIMS.md`, `paper/main.tex` | nothing |
| C-PILOT-NO-STALE | pilot | open | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `paper/main.tex` | a pilot collected again: the 16 run summaries are withdrawn (DECISIONS.md D043) and no count is published; then wave 1 component-level decomposition writing its counts to a committed summary |
| C-PILOT-WITHDRAWN | negative | supported | 6 | 1 | none | 0 | caught | `docs/CLAIMS.md`, `paper/main.tex` | nothing |
| C-NOT-FROZEN | limitation | supported | 3 | 1 | none | 0 | caught | `docs/CLAIMS.md`, `paper/main.tex` | nothing |
| C-LEAK | limitation | supported | 3 | 0 | none | 0 | caught | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/FREEZE.md`, `paper/main.tex` | nothing |
| C-NUMBER-CHANNEL | limitation | supported | 3 | 1 | none | 0 | no numeric value | `paper/main.tex` | nothing |
| C-TEMPORAL-FINDING | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/FREEZE.md`, `paper/main.tex` | waves 2 to 5: frontier rehearsal, gold review, tagged freeze, confirmatory run; no-go criteria NG4, NG5, NG6 |
| C-HYP-H1 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H2 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H3 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H4 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H5 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | the tag prereg-v1 and a single scoring of the held-out split; neither exists |
| C-HYP-H6 | confirmatory | open | 0 | 0 | none | 0 | no numeric value | `docs/CLAIMS.md`, `paper/main.tex` | suspended and not testable as built (DECISIONS.md D006); then the tag prereg-v1 and a single scoring |
| C-GATE-PLANTED | validation | supported | 5 | 1 | none | 0 | caught | `docs/CLAIMS.md`, `docs/FREEZE.md`, `paper/main.tex` | nothing |
| C-OUTSIDE-RESCORE | validation | open | 0 | 0 | none | 0 | no numeric value | `docs/FREEZE.md`, `docs/OUTSIDE_RESCORE.md`, `paper/main.tex` | no party outside the project has run scripts/outside_rescore.py; a rehearsal by the project does not count |
| C-DELTA-AUTHORITY-GATE | delta | supported | 1 | 0 | 3 abstract | 1 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-DELTA-BRAZIL-REFORM | delta | supported | 0 | 1 | 2 abstract | 4 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-EXT-PRICED-LOSS | extension | supported | 1 | 1 | 1 abstract | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-EXT-TEMPORAL-TAXONOMY | extension | supported | 0 | 1 | 4 abstract | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-EXT-EXECUTABLE-ORACLE | extension | supported | 0 | 1 | 4 abstract | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-EXT-CLUSTER-CI | extension | supported | 1 | 0 | 1 abstract | 0 | caught | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md`, `docs/EVIDENCE_MATRIX.md` | nothing |
| C-RET-BITEMPORAL | retired | retired | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/CLAIMS.md`, `docs/PAPER_OUTLINE_FALLBACK.md` | nothing |
| C-RET-NEWSVENDOR | retired | retired | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/CLAIMS.md`, `docs/PAPER_OUTLINE_FALLBACK.md` | nothing |
| C-RET-CATALA-LINEAGE | retired | retired | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/CLAIMS.md`, `docs/PAPER_OUTLINE_FALLBACK.md` | nothing |
| C-RET-FIRST-BRAZILIAN | retired | retired | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md` | nothing |
| C-RET-CONTAMINATION-FREE | retired | retired | 0 | 0 | none | 0 | no numeric value | `docs/SURVEY.md`, `docs/PAPER_OUTLINE_FALLBACK.md` | nothing |
<!-- END GENERATED: claim-evidence-matrix -->

## Positioning claims against the works they name

Each row is one work a delta or extension claim is stated against [C-DELTA-AUTHORITY-GATE],
[C-DELTA-BRAZIL-REFORM], [C-EXT-PRICED-LOSS], [C-EXT-TEMPORAL-TAXONOMY],
[C-EXT-EXECUTABLE-ORACLE], [C-EXT-CLUSTER-CI]. A delta whose works are all read as abstracts is
a statement about abstracts.

<!-- BEGIN GENERATED: positioning-matrix -->
| Claim | Class | Work | Area | First posted | Read | Abstract sentences quoted |
|---|---|---|---|---|---|---:|
| C-DELTA-AUTHORITY-GATE | delta | Mlang (arXiv:2011.07966) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2020-11-16 | abstract | 1 |
| C-DELTA-AUTHORITY-GATE | delta | TaxCalcBench (arXiv:2507.16126) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2025-07-22 | abstract | 0 |
| C-DELTA-AUTHORITY-GATE | delta | Law&Order (arXiv:2610.02792) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2026-10-02 | abstract | 1 |
| C-DELTA-BRAZIL-REFORM | delta | BR-TaxQA-R (arXiv:2505.15916) | Brazilian and Portuguese-language legal and tax work | 2025-05-21 | abstract | 1 |
| C-DELTA-BRAZIL-REFORM | delta | DOI 10.1007/978-3-031-79029-4_32 | Brazilian and Portuguese-language legal and tax work | 2025 | abstract | 0 |
| C-EXT-PRICED-LOSS | extension | arXiv:2508.21051 | Priced error, abstention and uncertainty reporting | 2025-08-28 | abstract | 1 |
| C-EXT-TEMPORAL-TAXONOMY | extension | arXiv:2605.23497 | Temporal validity of law: which version governs at a date | 2026-05-22 | abstract | 2 |
| C-EXT-TEMPORAL-TAXONOMY | extension | FiscalQA Pro (arXiv:2608.09393) | Temporal validity of law: which version governs at a date | 2026-08-10 | abstract | 2 |
| C-EXT-TEMPORAL-TAXONOMY | extension | TALD-Bench (arXiv:2608.14610) | Temporal validity of law: which version governs at a date | 2026-07-08 | abstract | 1 |
| C-EXT-TEMPORAL-TAXONOMY | extension | NitiBench+ (arXiv:2611.03576) | Temporal validity of law: which version governs at a date | 2026-11-02 | abstract | 1 |
| C-EXT-EXECUTABLE-ORACLE | extension | arXiv:2005.05257 | Executable law, statutory-reasoning benchmarks and testing of legal software | 2020-05-11 | abstract | 1 |
| C-EXT-EXECUTABLE-ORACLE | extension | DeonticBench (arXiv:2604.04443) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2026-04-06 | abstract | 1 |
| C-EXT-EXECUTABLE-ORACLE | extension | RuleArena (arXiv:2412.08972) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2024-12-12 | abstract | 1 |
| C-EXT-EXECUTABLE-ORACLE | extension | Mlang (arXiv:2011.07966) | Executable law, statutory-reasoning benchmarks and testing of legal software | 2020-11-16 | abstract | 1 |
| C-EXT-CLUSTER-CI | extension | arXiv:2411.00640 | Priced error, abstention and uncertainty reporting | 2024-11-01 | abstract | 0 |
<!-- END GENERATED: positioning-matrix -->

## Survey areas

<!-- BEGIN GENERATED: area-matrix -->
| Area | Works registered | Read as abstract only | Read in full text | With a quoted sentence | Named by a claim | Claims naming a work of the area |
|---|---:|---:|---:|---:|---:|---|
| Temporal validity of law: which version governs at a date | 8 | 8 | 0 | 5 | 4 | C-EXT-TEMPORAL-TAXONOMY |
| Temporal knowledge and conflict between parametric and supplied knowledge, outside law | 6 | 6 | 0 | 0 | 0 | none |
| Priced error, abstention and uncertainty reporting | 7 | 7 | 0 | 3 | 2 | C-EXT-PRICED-LOSS, C-EXT-CLUSTER-CI |
| Executable law, statutory-reasoning benchmarks and testing of legal software | 23 | 23 | 0 | 7 | 6 | C-DELTA-AUTHORITY-GATE, C-EXT-EXECUTABLE-ORACLE |
| Brazilian and Portuguese-language legal and tax work | 8 | 8 | 0 | 1 | 2 | C-DELTA-BRAZIL-REFORM |
| Tariff and product-code classification | 7 | 7 | 0 | 0 | 0 | none |
| Tax benchmarks and studies in other jurisdictions | 6 | 6 | 0 | 0 | 0 | none |
| Terminology check: existing uses of 'newsvendor' with language models | 2 | 2 | 0 | 0 | 0 | none |
<!-- END GENERATED: area-matrix -->

## What this matrix cannot show

- Whether a registered work, read in full, already does what a delta says no registered work
  does. That needs the full-text readings the survey's closing checklist asks for.
- Whether the search missed a work. The queries and their scope are in `docs/SURVEY.md`.
- Whether an artifact value is correct. The matrix shows that a document cannot drift from the
  artifact, not that the artifact is right; `CONTRACTS.md` section 7 and `ISSUES.md` say what
  checks each artifact.
