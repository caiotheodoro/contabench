# Strict parsing: the migration rehearsed, the reversal, and the signature

`docs/STRICT_JSON_OPERATOR_PACKET.md` states the two choices of `ISSUES.md` issue 25 and what
each policy reads. It lists the downstream steps of a policy and says they were not rehearsed.
This document is that rehearsal, and the gate a signature would have to pass. It decides
neither choice (`DECISIONS.md` D113). The tree's parsers are as they were.

**State: the tooling is committed and the full rehearsal has not completed.** The manifest
`data/manifests/strict_json_migration_rehearsal.json` is not in the tree, the generated block
at the end is empty, and `make strict-json-rehearsal-check` fails until
`scripts/strict_json_migration.py rehearse --write` (`make strict-json-rehearsal`) has run to
the end. What was and was not observed is in the decision entry. No model is called and no
`test_frozen` item is built. No withdrawn row is scored.

## What a rehearsal is

For each scenario the working tree is copied to a temporary directory. The policy is written
into the copy's parser as source text, not as a refusal on top of the tree's reading. Then, in
the copy:

- the edited parser and the packet's policy read one corpus (the packet's probes, the
  committed T1-Real answers, seeded hostile texts) and the readings are compared;
- the cheap gates run after the edit alone, which shows what the edit invalidates;
- the steps run in order: the stored fields of the T1-Real rows are set to what the parser
  reads in their unchanged `raw_text`; `contabench replay --rewrite-artifacts`; the README
  T1-Real rows are rewritten from the summaries; `gold-hashes --write`;
  `replay --write-receipt`; `arm-harness`; `scripts/recollection.py amend` for each decision
  the amendment file names; `scripts/paper.py build`; and, in one scenario, the recollection
  plan;
- every file whose bytes moved is listed with how it moved;
- the gates and a named set of test files run again;
- the tree's variants are written back and the same steps run again. The copy must then equal
  the first copy byte for byte. Nothing is restored from a saved file, so this is the reversal
  an operator without the history would run.

## What a rehearsal is not

- Not a decision, and not a result. A summary a copy took under another policy is not
  committed and is not in the README.
- Not `make validate`. The gates run are named in the manifest; so are the test files run and
  the ones left out, for their cost or because they read this manifest. Tests that fail in a copy after the migration are the ones
  that pin the reading being changed, or that hold a generated file this walk does not
  rebuild; the table names them, and an operator changes them with the behaviour.
- Not the prose. `CONTRACTS.md` section 6, `ISSUES.md` issue 25, the README sentences around
  the T1-Real table and the decision entry are written by hand and no copy has them.
- Not the mutation or named-defect reports, which take hours and hash the parser files.
- The envelope policy that refuses a fence is not walked.
- One interpreter. The copies ran under the interpreter that ran the script.

## Tools

| Command | What it does |
|---|---|
| `make strict-json-status` | Which policy each parser implements, by its source and by what it reads on the packet's probes. |
| `make strict-json-rehearsal` | Reruns every scenario and writes the manifest and the block below. Minutes; one process. |
| `make strict-json-rehearsal-check` | Compares the files the rehearsal depends on with the tree. Reruns nothing. |
| `make strict-json-signoff-check` | Holds `data/manifests/strict_json_signoff.json` to the tree, the packet, the rehearsal and `DECISIONS.md`. Passes on the unsigned record only while the parsers are the tree's. |
| `make strict-json-signoff-template ARGS="--amount-type P --t1-real-envelope Q"` | Prints the record and the line a signature would be. Writes nothing. |
| `scripts/strict_json_migration.py apply --decision Dnnn --amount-type P --t1-real-envelope Q` | The walk on the tree itself. Refused unless the entry named carries the signing line for exactly those policies. |

## Signing

The operator writes a dated `DECISIONS.md` entry with a reversal clause and, on a line of its
own in that entry, the line `signoff-template` prints. `apply` with that entry's id then
writes the parser and walks the steps. The record `data/manifests/strict_json_signoff.json` is
filled from the template with the entry's id and date. `signoff-check` fails when the record
names a policy the parser does not implement, when the parser was changed and the record is
unsigned, when the line is missing, quoted, indented, fenced, in another entry or withdrawn,
when the line is one the rendered page would not show as a line of its own (inside an HTML
comment or block or a math block, below a code span left open, continuing the text above it or
continued by the line below, or under an entry id that heads two entries; the page rules are
those of the authorization line, `DECISIONS.md` D094, D107 and D121),
when the consequences are not the packet's, or when the packet or the rehearsal changed after
the signature. The gate cannot tell who wrote the line; that is a matter of the commit.

A signature that keeps both of the tree's policies changes no file but the entry and the
record.

## Reversal

Before a signature there is nothing to reverse: delete nothing, the tree is unchanged. After
one, a line `WITHDRAWS-STRICT-JSON: <entry id>` in a later entry withdraws it (the marker and
the id withdraw wherever they stand on one line, as a list item, quoted or hidden, D121), and
`apply` with the tree's two policies under a new signing entry walks back. A completed rehearsal
records whether that walk restores every byte the forward walk moved, per scenario.

## Measurements

<!-- BEGIN GENERATED: strict-json-migration -->
<!-- END GENERATED: strict-json-migration -->
