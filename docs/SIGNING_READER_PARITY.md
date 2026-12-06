# Signing readers on hostile text: in memory, at the file, on a page (D167, D181)

Four readers decide whether a line of `DECISIONS.md` signs, grants or withdraws: the
authorization reader of `test_frozen` (`src/contabench/frozen.py`), the strict-parsing reader
(`scripts/strict_json_migration.py`), the H4 reader (`scripts/h4_signoff.py`) and the closure
reader (`scripts/closure_matrix.py`). This page is written by `scripts/signing_reader_parity.py`
(`make signing-reader-parity`; `make signing-reader-parity-check` writes nothing). It decides
nothing, signs nothing and authorizes nothing. No signing line is written to any file but the
two outputs; every signing line below exists in memory or in a temporary file. D181 changed the
H4 reader only; the script's remaining repairs are memory-only candidates and concrete patches
under `data/signing_reader_prototypes/`, none applied to the authorization or strict-parsing
reader.

## How to read it

Each context is read three ways. **In memory** is the reader on the string, as
`tests/test_signing_reader_contexts.py` reads it. **At the file** is the string written as bytes
to a temporary file and read back with `Path.read_text(encoding="utf-8")`, which is how each of
the four reads `DECISIONS.md`; the manifest field `how_each_reader_file_reads_files` lists every
`read_bytes` and `open` call of the four files, and none of them reads `DECISIONS.md`. **Page** is
one CommonMark implementation (`markdown-it-py`, a locked transitive dependency, not GitHub's
renderer and not an oracle) saying whether the line is a paragraph of its own. A context is a
**hazard** when a reader lets the line stand at the file and the page does not show it as a line
of its own; a withdrawal is a hazard when it fails across a gap the page shows as a gap. The other
disagreement, a reader refusing a line the page shows, costs a rewritten entry and moves no gate
(the rule of D121).

## What the tables say, in words

- **Carriage returns are a difference in memory only.** `Path.read_text` turns CRLF and a lone CR
  into a newline before any reader sees the text. At the file all four readers read the CRLF
  file, the CR on the signing line and the lone-CR file alike, and so does the page. The closure
  reader's CRLF refusal (D145) and the refusal of a lone-CR file by all four exist on strings
  only. D145's sentence that an operator whose checkout converts line ends "is told so by
  `make closure-status`" does not hold: `closure-status` reads the file with `read_text` and sees
  newlines.
- **No blank line between the line and a heading** (directly under its heading, the next heading
  directly below, a list item directly below): the authorization, strict-parsing and H4 readers
  stand, the closure reader refuses, and the page shows the line. Not a hazard; the closure reader
  is narrower, as D145 meant.
- **The empty-list-marker hazard is repaired in the H4 reader and open in two readers:** a line
  directly above a line holding only `- ` or `* ` and spaces stands in the authorization and
  strict-parsing readers, and the page does not show it as a paragraph of its own (with `-` it
  becomes a setext heading, with `*` the empty item cannot interrupt a paragraph and the line
  runs on). The remaining cause is `frozen._BULLET_LINE`: `[-*] ` takes a marker with nothing
  after it for a list item. The authorization reader is the reader of a `test_frozen` grant. No
  committed entry carries a grant, a signature or such a line.
- **Withdrawals:** the closure and H4 readers withdraw across every visible gap tried. The
  strict-parsing reader fails across a no-break space, U+2003 and U+202F (D145 named the first).
  The authorization reader withdraws across one ASCII space only: two spaces, a tab and the
  wider spaces fail. Each failure is listed by its reader as an ignored line, so none is silent.
  No reader withdraws across a zero-width space, which a page does not show as a gap.
- **A strict-parsing line naming no policy of the packet** is put in force by the reader; the gate
  refuses one step later (on the unsigned record because a signature is in force). It fails
  closed, as D150 said, and it also blocks a valid signature until withdrawn.

## The repair package (D181)

The rule of D121 is kept: narrow signing, widen withdrawing. The only repair applied in the tree
is the H4 repair. Its exact edit is two regex assignments in `scripts/h4_signoff.py`; its exact
rollback is `data/signing_reader_prototypes/h4_withdrawal_and_empty_bullet.rollback.patch`, with
`h4_withdrawal_and_empty_bullet.applied.patch` as the forward round trip. The file's SHA-256
moves, and the generated table below computes the consequence on this tree: no committed file
holds that digest, the file is in neither the engine fingerprint nor the RFB receipt file set,
and no gold, replay or leak-probe hash is owed. No H4 signature is committed, so rollback changes
no standing signature.

Every other candidate below is still applied in memory only. The table gives the hazards it
closes and opens and the committed files that hold a hash its edit would move (whole SHA-256 or
its first twelve characters, then files holding the hash of those; computed when the script
runs, stored without the digests). The holders under `data/manifests/ci_evidence/` are logs of
past hosted runs and `tests/test_ci_recording_derived.py` is a fixture: they hold the digest as
of their date and are records, not followers; the search does not tell the two apart. The
concrete smallest edits are patches under `data/signing_reader_prototypes/`; the package test
applies each to a scratch copy, reverses it and compares the bytes. None is applied here.

1. **Strict-parsing withdrawal and unknown policy** are
   `strict_withdrawal_any_white_space.patch` and `strict_line_names_a_packet_policy.patch`. Each
   is one regex assignment in `scripts/strict_json_migration.py`; the two compose in either
   order in the scratch test. The exact consequence of either edit is that the script's SHA-256
   moves, and with it the rehearsal manifest, run record, progress log and dry run listed in the
   generated table; the script is also bound by name in `BOUND_FILES` and `DRY_BOUND_FILES`.
   Neither edit is in the engine fingerprint or the RFB receipt file set. Rollback is `git apply
   -R` of the same patch against the tree it was applied to. Application is not decision-clean
   until the entry that applies it also reruns `make strict-json-rehearsal`; D150 already owes
   that rehearsal before an unwalked pair can be signed, so one rehearsal can pay for both
   repairs.
2. **Authorization empty bullet and withdrawal** are
   `authorization_bullet_needs_text.patch` and
   `authorization_withdrawal_any_white_space.patch`. The first is one regex assignment. The
   second splits the shared D076 line pattern so the revocation has a pattern of its own; the
   grant pattern is byte-for-byte the old one except that the revocation alternative is removed,
   so widening the withdrawal cannot widen a grant. They are prototyped separately and compose
   in scratch. Both edit `src/contabench/frozen.py`, which is in the engine fingerprint: the
   exact moved followers are computed in the generated table and include the gold-hash engine
   digest, replay receipt, leak-probe rehearsal, statute-mutant report and their followers. No
   gold value is expected to move because neither edit touches a generator, and the RFB receipt
   does not move because `frozen.py` is not one of its four files. Rollback is `git apply -R` of
   the patch or patches applied. Application is deliberately not made here: it is engine-moving
   and owes its own dated entry, `make manifests`, the leak-probe rehearsal and a statute-mutant
   run or an adoption under its own rule.
3. **No closure-reader repair is proposed.** It is already the narrowest signing reader and the
   widest withdrawing one on the scripted gaps. Its CRLF refusal remains a property of strings;
   the carriage-return documentation corrected by D181 says that explicitly rather than claiming
   that `make closure-status` sees a CRLF file after `read_text` has normalized it.

## Known limits

The page is one CommonMark implementation; the contexts are scripted by the author of the script;
the strict-parsing candidate repairs are patterns replaced in a loaded module, not edited files,
so a repair written into a file can differ. The patch tests prove exact application and
byte-for-byte rollback on scratch copies. They also import the exact patched authorization file
for the withdrawal and empty-bullet behaviour probes; the strict-parsing behaviour evidence is
the in-memory candidate table, not an imported patched harness. One interpreter (CPython 3.12),
one machine.

<!-- BEGIN GENERATED: signing-reader-parity -->

Written by `scripts/signing_reader_parity.py --write` (DECISIONS.md D167, D181). Page: markdown-it-py 4.3.0 commonmark preset; not GitHub's renderer.

### Contexts (in memory / at the file / page)

| Context | authorization | strict_parsing | h4 | closure |
|---|---|---|---|---|
| `plain` | stands / stands / shown | stands / stands / shown | stands / stands / shown | stands / stands / shown |
| `crlf_file` | stands / stands / shown | stands / stands / shown | stands / stands / shown | refused / stands / shown |
| `lone_cr_file` | refused / stands / shown | refused / stands / shown | refused / stands / shown | refused / stands / shown |
| `cr_on_the_line_only` | stands / stands / shown | stands / stands / shown | stands / stands / shown | refused / stands / shown |
| `lone_cr_neighbours` | refused / stands / shown | refused / stands / shown | refused / stands / shown | refused / stands / shown |
| `lone_cr_joins_the_line_above` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `directly_under_its_heading` | stands / stands / shown | stands / stands / shown | stands / stands / shown | refused / refused / shown |
| `next_heading_directly_below` | stands / stands / shown | stands / stands / shown | stands / stands / shown | refused / refused / shown |
| `list_item_directly_below` | stands / stands / shown | stands / stands / shown | stands / stands / shown | refused / refused / shown |
| `nbsp_line_above` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `setext_dash_below` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `setext_equals_below` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `dash_and_space_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown | refused / refused / not shown |
| `dash_and_two_spaces_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown | refused / refused / not shown |
| `star_and_space_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown | refused / refused / not shown |
| `dash_space_crlf_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown | refused / refused / not shown |
| `thematic_break_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `fence_directly_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `block_quote_directly_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `html_comment_around` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `backtick_fence_around` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |

### Withdrawals at the file (withdraws / fails)

| Gap | authorization | strict_parsing | h4 | closure |
|---|---|---|---|---|
| `space` | withdraws | withdraws | withdraws | withdraws |
| `two_spaces` | **fails** | withdraws | withdraws | withdraws |
| `tab` | **fails** | withdraws | withdraws | withdraws |
| `none` | **fails** | withdraws | **fails** | **fails** |
| `nbsp` | **fails** | **fails** | withdraws | withdraws |
| `em_space` | **fails** | **fails** | withdraws | withdraws |
| `narrow_nbsp` | **fails** | **fails** | withdraws | withdraws |
| `form_feed` | **fails** | **fails** | withdraws | withdraws |
| `line_separator` | **fails** | **fails** | withdraws | withdraws |
| `zero_width_space` | **fails** | **fails** | **fails** | **fails** |

### A strict-parsing line naming no policy of the packet

- the reader puts it in force: True
- the gate on the unsigned record refuses: True

### Repair applied by D181

| Repair | Files | Direction | Files holding a moved hash | Engine fingerprint | RFB receipt files |
|---|---|---|---|---|---|
| `h4_withdrawal_and_empty_bullet` | `scripts/h4_signoff.py` | widens withdrawing and narrows signing in the H4 reader only | none | none | none |

### Candidate repairs, applied in memory only

| Candidate | Files | Direction | Hazards closed | Hazards opened | Files holding a moved hash | Bound by name |
|---|---|---|---|---|---|---|
| `bullet_needs_text` | `src/contabench/frozen.py` | narrows signing and granting | 8 | 0 | `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391577633.log`, `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391578054.log`, `data/manifests/ci_evidence/283c4b886121021da4f0e6e84bcacd34258c4e68/job_145935093814.log`, `data/manifests/ci_evidence/283c4b886121021da4f0e6e84bcacd34258c4e68/job_145935095327.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435094804.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435095067.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941662793.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941663172.log`, `data/manifests/ci_evidence/79df482e6a9d7cd9b9cc5f65ec82ba0ada68a7de/job_145004951953.log`, `data/manifests/ci_evidence/7dd36ef3e4bb3dfdec91d1cfb4d5ad4bae4fbf8b/job_145004882598.log`, `data/manifests/ci_evidence/7e8b1a92e015dbd9a20ce5b8c5d5c141dbcb84c0/job_145005172151.log`, `data/manifests/ci_evidence/98fff1a9e2720afa936178eb85386b2e40c16b3e/job_145832622891.log`, `data/manifests/ci_evidence/98fff1a9e2720afa936178eb85386b2e40c16b3e/job_145832623296.log`, `data/manifests/ci_evidence/b49374f1eb180fc448d5b31dc7d1046c5a8ae835/job_144267244370.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004958920.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004959361.log`, `data/manifests/ci_evidence/fc9839ae4b7f4f084e4c7559e7bf67f51c1eafc4/job_145024728867.log`, `data/manifests/ci_evidence/ffb8ed3e68e3e70fe71abadf056d50c243ced08d/job_145841667656.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839134875.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839135106.log`, `data/manifests/ci_receipt.json`, `data/manifests/decision_scope.json`, `data/manifests/gold_hashes.json`, `data/manifests/leak_probe_rehearsal.json`, `data/manifests/operator_execution_runbook.json`, `data/manifests/pilot_pending_amendments.json`, `data/manifests/recollection_plan.json`, `data/manifests/replay_receipt.json`, `data/manifests/statute_mutants_freshness.json`, `data/manifests/statute_mutants_report.json`, `data/manifests/statute_report_adoption.json`, `data/manifests/statute_report_adoption_history.json`, `docs/DECISION_SCOPE.md`, `docs/OPERATOR_EXECUTION_RUNBOOK.md`, `paper/generated/tab-provenance.tex`, `tests/test_ci_recording_derived.py` | none |
| `authorization_withdrawal_any_white_space` | `src/contabench/frozen.py` | widens withdrawing only | 5 | 0 | `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391577633.log`, `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391578054.log`, `data/manifests/ci_evidence/283c4b886121021da4f0e6e84bcacd34258c4e68/job_145935093814.log`, `data/manifests/ci_evidence/283c4b886121021da4f0e6e84bcacd34258c4e68/job_145935095327.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435094804.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435095067.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941662793.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941663172.log`, `data/manifests/ci_evidence/79df482e6a9d7cd9b9cc5f65ec82ba0ada68a7de/job_145004951953.log`, `data/manifests/ci_evidence/7dd36ef3e4bb3dfdec91d1cfb4d5ad4bae4fbf8b/job_145004882598.log`, `data/manifests/ci_evidence/7e8b1a92e015dbd9a20ce5b8c5d5c141dbcb84c0/job_145005172151.log`, `data/manifests/ci_evidence/98fff1a9e2720afa936178eb85386b2e40c16b3e/job_145832622891.log`, `data/manifests/ci_evidence/98fff1a9e2720afa936178eb85386b2e40c16b3e/job_145832623296.log`, `data/manifests/ci_evidence/b49374f1eb180fc448d5b31dc7d1046c5a8ae835/job_144267244370.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004958920.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004959361.log`, `data/manifests/ci_evidence/fc9839ae4b7f4f084e4c7559e7bf67f51c1eafc4/job_145024728867.log`, `data/manifests/ci_evidence/ffb8ed3e68e3e70fe71abadf056d50c243ced08d/job_145841667656.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839134875.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839135106.log`, `data/manifests/ci_receipt.json`, `data/manifests/decision_scope.json`, `data/manifests/gold_hashes.json`, `data/manifests/leak_probe_rehearsal.json`, `data/manifests/operator_execution_runbook.json`, `data/manifests/pilot_pending_amendments.json`, `data/manifests/recollection_plan.json`, `data/manifests/replay_receipt.json`, `data/manifests/statute_mutants_freshness.json`, `data/manifests/statute_mutants_report.json`, `data/manifests/statute_report_adoption.json`, `data/manifests/statute_report_adoption_history.json`, `docs/DECISION_SCOPE.md`, `docs/OPERATOR_EXECUTION_RUNBOOK.md`, `paper/generated/tab-provenance.tex`, `tests/test_ci_recording_derived.py` | none |
| `strict_withdrawal_any_white_space` | `scripts/strict_json_migration.py` | widens withdrawing only | 3 | 0 | `data/manifests/strict_json_migration_rehearsal.json`, `data/manifests/strict_json_migration_rehearsal_progress.jsonl`, `data/manifests/strict_json_migration_rehearsal_run.json`, `data/manifests/strict_json_rehearsal_dry_run.json` | scripts/strict_json_migration.py BOUND_FILES (the rehearsal manifest); scripts/strict_json_migration.py DRY_BOUND_FILES (the dry run) |
| `strict_line_names_a_packet_policy` | `scripts/strict_json_migration.py` | narrows signing | 0 | 0 | `data/manifests/strict_json_migration_rehearsal.json`, `data/manifests/strict_json_migration_rehearsal_progress.jsonl`, `data/manifests/strict_json_migration_rehearsal_run.json`, `data/manifests/strict_json_rehearsal_dry_run.json` | scripts/strict_json_migration.py BOUND_FILES (the rehearsal manifest); scripts/strict_json_migration.py DRY_BOUND_FILES (the dry run) |

<!-- END GENERATED: signing-reader-parity -->
