# Fallback paper outline: engine and validation, no temporal claim

**Status: outline only. No section is drafted and none may be until its gate passes.** This is
the paper that remains if the temporal-shift paper is abandoned. It is written now so that the
choice at the end of the rehearsal wave is between two defined things.

## When this outline is used

| Trigger | Condition, as fixed in the roadmap | What is written |
|---|---|---|
| NG4 | every frontier model's closed-book stale rate is bounded near zero and the statute arm is at ceiling | this outline |
| NG5 | on every frontier model the lower bound of stale minus anticipation is not above zero | this outline; the behaviour is reported as date-insensitive summation, a prompt finding |
| NG6 | a wording-only ablation removes most of the directional effect | this outline; the effect is recorded as a prompt artefact |
| NG9 | no budget for the frontier rehearsal | sections on the engine, validation and limits only, as a technical report |

The thresholds live in the roadmap and, after the freeze, in `PRE-REGISTRATION.md`; this file
repeats none of them. Whether to accept this paper or stop is the operator's decision.

## The one claim

An executable, date-indexed oracle for Brazil's consumption-tax transition whose reform
arithmetic is gated on agreement with the tax authority's own open calculator, released with a
map of which gold is checked by what [C-RFB-AGREE], [C-GOLD-COVERAGE].

## What this paper must not claim

- Any model capability or temporal behaviour as a finding [C-TEMPORAL-FINDING]. No pilot row
  exists today: the pilot is withdrawn (`DECISIONS.md` D043). If one is collected again, it is
  shown as a pipeline check and labelled as such [C-PILOT-NO-STALE].
- That the temporal instrument works, unless the scripted-policy test has passed
  [C-ENDPOINT-DIRECTIONAL].
- Gold correctness beyond the checked scope [C-GOLD-COVERAGE], unless the review has run
  [C-GOLD-REVIEW].
- Priority beyond the two deltas and their search scope [C-DELTA-AUTHORITY-GATE],
  [C-DELTA-BRAZIL-REFORM], [C-RET-FIRST-BRAZILIAN].
- Any retired label [C-RET-BITEMPORAL], [C-RET-NEWSVENDOR], [C-RET-CATALA-LINEAGE],
  [C-RET-CONTAMINATION-FREE].

## Sections

Each slot names its claim, the artifact that fills it and whether that artifact exists today.
"Missing" means the section cannot be written yet.

### Abstract and introduction

| Slot | Claim | Source | Today |
|---|---|---|---|
| What the oracle covers | [C-TRAJECTORIES] | `MEASUREMENT_CARD.json`, generator | exists |
| Agreement with the authority's calculator, with scope | [C-RFB-AGREE] | `data/manifests/rfb_diff_fuzz_receipt.json` | exists |
| Bound on gold error from professional review | [C-GOLD-REVIEW] | review marks | missing |
| Statement that no behavioural finding is made | [C-TEMPORAL-FINDING] | decision entry recording the trigger | missing until the trigger fires |

### Related work

Written from `docs/SURVEY.md` after its closing checklist is done. Contributions are stated as
two deltas [C-DELTA-AUTHORITY-GATE], [C-DELTA-BRAZIL-REFORM] and four extensions
[C-EXT-PRICED-LOSS], [C-EXT-TEMPORAL-TAXONOMY], [C-EXT-EXECUTABLE-ORACLE], [C-EXT-CLUSTER-CI].

### Engine

| Slot | Claim | Source | Today |
|---|---|---|---|
| Rule registry: citation, validity window, status per rule | [C-EXT-EXECUTABLE-ORACLE] | `src/contabench/rules/registry.py` | exists; table of rules by statute and status not generated |
| Statute corpus built from official text | [C-DELTA-BRAZIL-REFORM] | `data/statutes/corpus.json`, `scripts/build_statute_corpus.py` | exists |
| Conventions that are not law | [C-GOLD-COVERAGE] | `CONTRACTS.md` | exists; wave-0 additions pending |
| Component fields per tax in the engine output | [C-ENDPOINT-DIRECTIONAL] | engine, schema, gold | missing |

### Validation

The centre of the paper. One table: family by kind of evidence (authority calculator, authority
worked example, authority table, statute-text test, professional review, none).

| Slot | Claim | Source | Today |
|---|---|---|---|
| Live differential fuzz and what it excludes | [C-RFB-AGREE] | receipt, `tests/test_rfb_receipt.py` | exists |
| Negative control | [C-RFB-NEGCTRL] | receipt | exists |
| Worked examples and table checks | [C-GOLD-COVERAGE] | `tests/test_simples_official_examples.py`, `data/manifests/tipi_ipi_check.json` | exists, narrow |
| Coverage matrix generated from code | [C-GOLD-COVERAGE] | a generator for the matrix | missing |
| Professional review with a bound stated in advance | [C-GOLD-REVIEW] | review protocol and marks | missing |
| History of gold defects, by the instrument that found each | [C-GOLD-COVERAGE] | `DECISIONS.md`; a machine-readable ledger | prose exists; ledger missing |
| Mutation strength of the test suite | [C-RFB-NEGCTRL] | a committed mutation report | missing |

The defect history is presented as evidence about the gold. It counts in the paper's favour
only if the review bound exists [C-GOLD-REVIEW].

### Benchmark construction

| Slot | Claim | Source | Today |
|---|---|---|---|
| Families, trajectories, controls | [C-TRAJECTORIES] | generator, `MEASUREMENT_CARD.json` | exists; controls with non-zero gold missing |
| Splits and overlap | [C-LEAK] | `data/manifests/leak_probe.json` | exists |
| Gold-hash manifest and replay | [C-TRAJECTORIES] | manifest, `make replay` | missing |

### Scoring, as instrument only

| Slot | Claim | Source | Today |
|---|---|---|---|
| Priced asymmetric loss, as an extension, with a derivation per coefficient | [C-EXT-PRICED-LOSS] | `src/contabench/eval/loss.py`; derivation document | code exists; derivation missing |
| Cluster-aware intervals | [C-EXT-CLUSTER-CI] | `MEASUREMENT_CARD.json` | exists for floors |
| Temporal labels on scripted policies, not on models | [C-EXT-TEMPORAL-TAXONOMY], [C-ENDPOINT-DIRECTIONAL] | scripted-policy test | missing |

### Floors and pipeline check

| Slot | Claim | Source | Today |
|---|---|---|---|
| Every floor, every table | [C-FLOORS] | `MEASUREMENT_CARD.json` | exists on the development split |
| Pilot rows, labelled not a result | [C-PILOT-NO-STALE] | none in the tree | withdrawn (`DECISIONS.md` D043); rows kept under `data/withdrawn/pilot_d043/`; to be collected again |
| Rehearsal outcome that fired the trigger, in the fixed wording | [C-TEMPORAL-FINDING] | decision entry, analysis script output | missing |

### Limitations

Synthetic items from one template per family [C-LEAK]; gold unreviewed outside the checked
arithmetic [C-GOLD-COVERAGE]; one country and one reform; reference rates after the first
reform year are inputs, not law; pilot models only [C-PILOT-NO-STALE]; the search behind the
deltas [C-DELTA-AUTHORITY-GATE].

### Reproducibility statement

Lockfile, continuous integration, replay, engine fingerprint and an outside reproduction report
[C-TRAJECTORIES]. All but the fingerprint of the fuzzed files are missing today.

## Gates before drafting

- The claims gate passes with every source of the paper in `gated_documents`.
- No slot above reads "missing" for a section being drafted.
- The trigger is recorded in a dated `DECISIONS.md` entry in the wording fixed in advance.
- `docs/SURVEY.md` has completed its closing checklist.
