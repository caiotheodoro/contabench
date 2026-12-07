# Leak probe: operator packet (issue 22)

This is what the operator needs in order to decide on the one probe the freeze requires. It
decides nothing. `test_frozen` was not built to write it, and no entry in `DECISIONS.md`
authorizes an access. The rules are in `CONTRACTS.md` section 5 (D058, D076); the rehearsal is
`make leak-probe-rehearsal`, on a stand-in split in a temporary copy.

## State of the tree

- `make leak-probe-check` prints the state. The evidence in `data/manifests/leak_probe.json`
  was adopted from the wave-1 integration, was authorized by no entry, has not been reproduced,
  and was measured on another engine. The freeze item `leak-evidence-current` fails.
- Any change under `src/contabench`, including the one that added this packet, keeps it stale.
  A probe is worth authorizing only on the engine to be tagged.

## Decisions that are the operator's

Each is open. Nothing in the tree takes one of them.

1. **The accesses before D058.** Accept them as they stand, or declare the split spent and
   change the seed. D058 records them as a deviation from a session constraint and counts none,
   because the runs were not logged (`before_protocol` in the ledger).
2. **The seed** (`docs/FREEZE.md`, `seed-decision`): keep the published seed or take a private
   one. Under a private seed the probe must read the seed from outside the tree, and that
   change is not written. Decide this before the probe: a probe on a seed that is then
   replaced is an access that bought nothing.
3. **When to authorize the probe.** After every engine change that is planned before the tag
   (issues 19 and 26 both change the generator), since each later change makes the evidence
   stale again and a second probe is a second access.
4. **What happens if the probe fails.** A failed probe is recorded, and from then on
   `make validate` fails on every commit until a later authorized probe passes (see the table).
   The alternatives are to accept that, or to decide beforehand in an entry how the generator
   is fixed and re-probed. The gate's threshold is not to be raised (D058).
5. **Whether one entry authorizes one probe** (D076 made it so; its reversal clause says how
   to undo it), and whether the two other purposes, `freeze_generation` and
   `confirmatory_run`, need a ledger of their own. They have none: nothing counts those
   accesses today.
6. **Whether a commit and a clean tree are part of the record.** The record binds the engine
   fingerprint, the probe sources and the reference items. It does not hold a commit id and
   does not check that the working tree is clean.

## The procedure, once decided

1. Bring the tree to the engine to be tagged. Run `make manifests` and commit.
2. Run `make leak-probe-preflight`. It builds `dev` and `val_cal` only and lists every reason
   the probe would be refused. It should list none.
3. Write a dated `DECISIONS.md` entry with a reversal clause. The grant is a line of its own
   in that entry: optionally a bullet and one bold label, then the marker `AUTHORIZES-TEST-FROZEN-ACCESS`, a colon, a
   space, the entry's own id, a space and the purpose `leak_probe`, optionally in backticks,
   and nothing else on the line. A sentence that quotes it grants nothing. Since D094 the
   line is also read on the page: write it as a list item among the entry's list items,
   starting at the first column, with no label or the label `**Access:**`, and leave the
   line below it blank or start another list item there. An indented line, another label, an
   HTML comment, an HTML element left open above it, a fenced block, or a bare line straight
   under a sentence grants nothing, and the refusal says which. Since D107 a grant is also
   refused when any line above it in the file, outside a fenced block, leaves a backtick
   unclosed on that line or holds two dollar signs in a row outside a code span; the refusal
   names that line, and rewriting it restores the grant. Commit the entry.
4. Run `make leak-probe-preflight DECISION=<id>`. It should list nothing.
5. Run `make leak-probe DECISION=<id>` once. It builds the split in memory, writes the counts
   to `data/manifests/leak_probe.json`, appends one record to
   `data/manifests/leak_probe_access.json`, and writes no item. There is no dry run that builds
   the split. Commit both files, whatever the counts are.
6. Run `make leak-probe-check` and `make freeze-check`. Do not change the engine afterwards.

To withdraw an authorization, before or after its probe, write a later entry with a line of
its own of the same shape that starts with `REVOKES-TEST-FROZEN-ACCESS`. A withdrawal is read by D076's rule alone:
it withdraws wherever it stands outside a fenced block and a block quote, a comment included (D094). Before the probe, the entry no longer issues
an access. After it, the record stays, the evidence reads `revoked`, and the freeze item fails.
A withdrawal is not undone; a new access needs a new entry.

The spelling is deliberately ASCII-strict for both markers. Use single ordinary spaces exactly
where the forms above show them. A no-break space, a tab inside the marker form, a full-width
colon, an invisible Unicode character or trailing prose makes the line no grant and no
withdrawal. This cuts both ways: a malformed withdrawal leaves the grant standing. The strict
boundary is pinned by `tests/test_gb_grant_strict_boundaries.py`; describing that boundary is
not a decision to broaden it.

If the probe is interrupted after the evidence file is written and before the ledger is, the
check fails on an evidence file no record names and the next probe is refused. No command
repairs that state: the access took place, and how it is recorded is for an entry to say.

## What the rehearsal showed

<!-- BEGIN GENERATED: rehearsal -->

Generated by `scripts/leak_probe_rehearsal.py` from `data/manifests/leak_probe_rehearsal.json`. Every row is of the stand-in, on a temporary copy; none is of `test_frozen`.

| Step | Probe | Records | State | `make validate` step | Freeze item |
|---|---|---|---|---|---|
| the committed files, copied | none | 1 | `stale` | passes | fails |
| entry D900 grants; probe on the clean stand-in | ran | 2 | `current` | passes | passes |
| the same access used a second time | refused before the build | 2 | `current` | passes | passes |
| an engine file that is not a probe source changes | none | 2 | `stale` | passes | fails |
| that file is restored byte for byte | none | 2 | `current` | passes | passes |
| a generator source changes | none | 2 | `stale` | passes | fails |
| `make manifests` on the changed engine | none | 2 | `stale` | passes | fails |
| entry D901 grants; probe on the clean stand-in | ran | 3 | `current` | passes | passes |
| entry D902 withdraws D901 after its probe | none | 3 | `revoked` | passes | fails |
| a probe under the withdrawn D901 | refused before the build | 3 | `revoked` | passes | fails |
| entry D903 grants; probe on the stand-in with planted repeats | ran | 4 | `current` | fails | fails |
| entry D904 grants; probe on the clean stand-in | ran | 5 | `current` | passes | passes |

- Authorization texts tried: 37; granted: 9; as expected: 37. Texts the reading before D076 granted and this one refuses: 18 (sentence that says the entry does not grant; words after the line; block quote; fenced block; HTML comment over several lines; indented line; bare line straight under a list item; line continued by the line below; bold label that is not the label; collapsed HTML element; entry that exists only inside a fence of another; inline code span left open above, across a blank line; block of two dollar signs around the line; id heads two entries; a `## ` line inside the entry; withdrawn in a later entry; withdrawn in the same entry; withdrawn before the first entry).
- Refusals tried before the build: 11; the stand-in was built in 0 of them and a file was written in 0.
- Planted repeats, expected and counted: signature 3 and 3; decision tuple 7 and 7.

| Attempt to undo a recorded access | `make validate` step notices | `ledger_extends` notices | Next probe refused |
|---|---|---|---|
| the failed probe and the probe after it removed, the evidence file left as it is | no | yes | no |
| a middle record removed and the rest renumbered | no | yes | no |
| the gate of an earlier failed record rewritten as passed | no | yes | no |
| the statement on unlogged runs before D058 rewritten | no | yes | no |
| the process dies after the evidence is written and before the ledger | yes | no | yes |

- Expectations held: 15 of 15. The real generator was asked for: dev, val_cal.

<!-- END GENERATED: rehearsal -->

## What it does not show

- Nothing about `test_frozen`: not its counts, not whether its gate passes, not how long the
  probe takes. The stand-in is drawn by the `dev` generator at another seed.
- The rows marked "no" under "`make validate` step notices" are removals and edits of the
  ledger that `make leak-probe-check` cannot see, because it reads one tree. They are caught by
  `tests/test_leak_probe_rehearsal.py`, which compares the ledger with every version of it in
  the clone's history, and so only where that history exists.
- The guard still stops accidents and not intent (D058, known limit 1): the seed is printed,
  and code that patches the guard builds what it likes. Since D095 the family generators
  refuse the split by themselves, an access builds only when issued from this tree's
  `DECISIONS.md` and, for a probe, only inside the probe that records it, and the preflight
  refuses on a tree where a generator has lost its guard. Those refusals are exercised in
  `data/manifests/frozen_guard_controls.json` (`make frozen-guard-controls`), on scripted
  accesses only; the authorized path itself has run on stand-ins and never on the split.
