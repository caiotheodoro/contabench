# Signing readers on hostile text: in memory, at the file, on a page (D167)

Four readers decide whether a line of `DECISIONS.md` signs, grants or withdraws: the
authorization reader of `test_frozen` (`src/contabench/frozen.py`), the strict-parsing reader
(`scripts/strict_json_migration.py`), the H4 reader (`scripts/h4_signoff.py`) and the closure
reader (`scripts/closure_matrix.py`). This page is written by `scripts/signing_reader_parity.py`
(`make signing-reader-parity`; `make signing-reader-parity-check` writes nothing). It decides
nothing, signs nothing, authorizes nothing and changes no reader. No line is written to any file
but the two outputs; every signing line below exists in memory or in a temporary file.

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
- **A new hazard on the granting side:** a line directly above a line holding only `- ` or `* `
  and spaces stands in the authorization, strict-parsing and H4 readers, and the page does not
  show it as a paragraph of its own (with `-` it becomes a setext heading, with `*` the empty item
  cannot interrupt a paragraph and the line runs on). The cause is one pattern,
  `frozen._BULLET_LINE` (and `h4_signoff._BULLET`, a copy): `[-*] ` takes a marker with nothing
  after it for a list item. The authorization reader is the reader of a `test_frozen` grant. No
  committed entry carries a grant, a signature or such a line.
- **Withdrawals:** the closure reader withdraws across every visible gap tried. The strict-parsing
  reader fails across a no-break space, U+2003 and U+202F (D145 named the first). The
  authorization and H4 readers withdraw across one ASCII space only: two spaces, a tab and the
  wider spaces fail. Each failure is listed by its reader as an ignored line, so none is silent.
  No reader withdraws across a zero-width space, which a page does not show as a gap.
- **A strict-parsing line naming no policy of the packet** is put in force by the reader; the gate
  refuses one step later (on the unsigned record because a signature is in force). It fails
  closed, as D150 said, and it also blocks a valid signature until withdrawn.

## The smallest safe path (proposed, not taken)

The rule of D121 is kept: narrow signing, widen withdrawing. Each candidate below is applied in
memory only, and the table gives the hazards it closes and opens and the committed files that hold
a hash its edit would move (whole SHA-256 or its first twelve characters, then files holding the
hash of those; computed when the script runs, stored without the digests). The holders under
`data/manifests/ci_evidence/` are logs of past hosted runs and `tests/test_ci_recording_derived.py`
is a fixture: they hold the digest as of their date and are records, not followers; the search
does not tell the two apart.

1. **`h4_withdrawal_any_white_space`** moves no file but `scripts/h4_signoff.py`: no committed file
   holds its hash and no list binds it by name. It is the cheapest repair and needs only its own
   entry and the H4 tests.
2. **`strict_withdrawal_any_white_space`** and **`strict_line_names_a_packet_policy`** edit a file
   the rehearsal binds (`BOUND_FILES`, `DRY_BOUND_FILES`): the rehearsal manifest, its run record,
   its progress log and the dry run go stale, and only `make strict-json-rehearsal` (one heavy
   process) makes them current. D150 already owes a new rehearsal before any unwalked pair can be
   signed; the two repairs belong in the entry that runs it, so that one rehearsal pays for both.
3. **`bullet_needs_text`** edits `src/contabench/frozen.py`, which is in the engine fingerprint:
   the gold-hash manifest's engine digest, the replay receipt, the leak-probe rehearsal, the
   statute-mutant report and the files that follow them move, and `make manifests`, the
   leak-probe rehearsal and a statute-mutant run are owed. No gold value moves (the edit touches no
   generator), and the RFB receipt does not move (`frozen.py` is not one of its four files). It is
   the one hazard on the granting side and the most expensive edit; it is the operator's or the
   integrator's to schedule, and until then the hazard stands, held by name in
   `tests/test_signing_reader_parity.py`.
4. **No candidate is offered for the authorization withdrawal.** Its pattern is shared with the
   grant (`frozen._OWN_LINE`); widening it would widen grants. A repair needs a revocation pattern
   of its own, in the same entry as (3).

## Known limits

The page is one CommonMark implementation; the contexts are scripted by the author of the script;
the candidate repairs are patterns replaced in a loaded module, not edited files, so a repair
written into a file can differ; one interpreter (CPython 3.12), one machine.

<!-- BEGIN GENERATED: signing-reader-parity -->

Written by `scripts/signing_reader_parity.py --write` (DECISIONS.md D167). Page: markdown-it-py 4.3.0 commonmark preset; not GitHub's renderer.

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
| `dash_and_space_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown |
| `dash_and_two_spaces_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown |
| `star_and_space_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown |
| `dash_space_crlf_below` | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | stands / stands / not shown **(hazard)** | refused / refused / not shown |
| `thematic_break_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `fence_directly_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `block_quote_directly_below` | refused / refused / shown | refused / refused / shown | refused / refused / shown | refused / refused / shown |
| `html_comment_around` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |
| `backtick_fence_around` | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown | refused / refused / not shown |

### Withdrawals at the file (withdraws / fails)

| Gap | authorization | strict_parsing | h4 | closure |
|---|---|---|---|---|
| `space` | withdraws | withdraws | withdraws | withdraws |
| `two_spaces` | **fails** | withdraws | **fails** | withdraws |
| `tab` | **fails** | withdraws | **fails** | withdraws |
| `none` | **fails** | withdraws | **fails** | **fails** |
| `nbsp` | **fails** | **fails** | **fails** | withdraws |
| `em_space` | **fails** | **fails** | **fails** | withdraws |
| `narrow_nbsp` | **fails** | **fails** | **fails** | withdraws |
| `form_feed` | **fails** | **fails** | **fails** | withdraws |
| `line_separator` | **fails** | **fails** | **fails** | withdraws |
| `zero_width_space` | **fails** | **fails** | **fails** | **fails** |

### A strict-parsing line naming no policy of the packet

- the reader puts it in force: True
- the gate on the unsigned record refuses: True

### Candidate repairs, applied in memory only

| Candidate | Files | Direction | Hazards closed | Hazards opened | Files holding a moved hash | Bound by name |
|---|---|---|---|---|---|---|
| `bullet_needs_text` | `src/contabench/frozen.py`, `scripts/h4_signoff.py` | narrows signing and granting | 12 | 0 | `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391577633.log`, `data/manifests/ci_evidence/222641ceed47e0d7b85b2633e754fc0793f21937/job_144391578054.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435094804.log`, `data/manifests/ci_evidence/5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a/job_144435095067.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941662793.log`, `data/manifests/ci_evidence/756faac4811a7f50c4f8a530f607fba6e2d7526e/job_144941663172.log`, `data/manifests/ci_evidence/79df482e6a9d7cd9b9cc5f65ec82ba0ada68a7de/job_145004951953.log`, `data/manifests/ci_evidence/7dd36ef3e4bb3dfdec91d1cfb4d5ad4bae4fbf8b/job_145004882598.log`, `data/manifests/ci_evidence/7e8b1a92e015dbd9a20ce5b8c5d5c141dbcb84c0/job_145005172151.log`, `data/manifests/ci_evidence/b49374f1eb180fc448d5b31dc7d1046c5a8ae835/job_144267244370.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004958920.log`, `data/manifests/ci_evidence/e39bd3501a1d58db1b140660cf1a93a17009b802/job_145004959361.log`, `data/manifests/ci_evidence/fc9839ae4b7f4f084e4c7559e7bf67f51c1eafc4/job_145024728867.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839134875.log`, `data/manifests/ci_evidence/ffc66244056cf470ba1011d9996c5dd34693532b/job_144839135106.log`, `data/manifests/ci_receipt.json`, `data/manifests/decision_scope.json`, `data/manifests/gold_hashes.json`, `data/manifests/leak_probe_rehearsal.json`, `data/manifests/pilot_pending_amendments.json`, `data/manifests/recollection_plan.json`, `data/manifests/regeneration_only_exercise.json`, `data/manifests/replay_receipt.json`, `data/manifests/statute_mutants_freshness.json`, `data/manifests/statute_mutants_report.json`, `data/manifests/statute_report_adoption.json`, `data/manifests/statute_report_adoption_history.json`, `docs/DECISION_SCOPE.md`, `paper/generated/tab-provenance.tex`, `tests/test_ci_recording_derived.py` | none |
| `strict_withdrawal_any_white_space` | `scripts/strict_json_migration.py` | widens withdrawing only | 3 | 0 | `data/manifests/strict_json_migration_rehearsal.json`, `data/manifests/strict_json_migration_rehearsal_progress.jsonl`, `data/manifests/strict_json_migration_rehearsal_run.json`, `data/manifests/strict_json_rehearsal_dry_run.json` | scripts/strict_json_migration.py BOUND_FILES (the rehearsal manifest); scripts/strict_json_migration.py DRY_BOUND_FILES (the dry run) |
| `h4_withdrawal_any_white_space` | `scripts/h4_signoff.py` | widens withdrawing only | 5 | 0 | none | none |
| `strict_line_names_a_packet_policy` | `scripts/strict_json_migration.py` | narrows signing | 0 | 0 | `data/manifests/strict_json_migration_rehearsal.json`, `data/manifests/strict_json_migration_rehearsal_progress.jsonl`, `data/manifests/strict_json_migration_rehearsal_run.json`, `data/manifests/strict_json_rehearsal_dry_run.json` | scripts/strict_json_migration.py BOUND_FILES (the rehearsal manifest); scripts/strict_json_migration.py DRY_BOUND_FILES (the dry run) |

<!-- END GENERATED: signing-reader-parity -->
