# Validation-receipt portability and provenance

This document is the consumption protocol for local validate receipts hardened in DECISIONS.md
D278. It is not a validation receipt and does not validate this tree.

## The boundary exactly

A `make validate-receipt` run is local evidence of one command on one commit and tree. It is
never hosted CI evidence, never cryptographic authenticity, and never evidence for a descendant
or any other commit. The receipt remains a file a person can edit. The hardening is about making
that narrow provenance portable and machine-checkable, not about promoting it.

`SCRATCH=1` means the exact git source tree was checked out outside the recording checkout. It
does **not** mean sterile. The scratch checkout is built from git objects, but the Python,
pytest, ruff and installed distributions are still recorder/host tools injected into the run.
In-place mode is weaker in a different way: the worktree is clean under git status, but ignored
files can still exist beside it.

Revision-2 receipts use a controlled environment allowlist. Agent, test, git and secret-shaped
variables are not passed to the validate process; inherited variable values and dropped variable
names are not written into the receipt. This reduces hidden environment influence. It is still
not a clean room, container, hosted runner or fresh `uv sync` environment.

## Files and digests

For commit `<sha>` and attempt `<n>`, a new local receipt directory contains:

- `<sha>.json` — the raw validate receipt read by the push gate;
- `<sha>.attempt-<n>.log` — the complete local output of that attempt;
- `<sha>.attempt-<n>.log.gz` — deterministic gzip packaging of the same bytes for adoption;
- `<sha>.portable.json` — the portable provenance companion binding the raw receipt, log,
  progress digest, environment capture and consumption controls;
- `progress/<sha>.json` — durable attempt state, outside the flat receipt glob. Revision-2 raw
  receipts name this location relative to the receipt directory and do not serialize the
  machine-local absolute progress path.

Attempt logs are immutable by name. A repeated timeout or interruption uses a new attempt number
rather than overwriting the log named by the earlier attempt. `<sha>.json` is the latest completed
receipt file, not a cumulative receipt series: earlier completed outcomes, interruptions and
timeouts are read from `progress/<sha>.json` beside the immutable attempt logs, never inferred
away. The log artifact is complete output
evidence, but output text can still mention machine-local paths; that does not make the
environment sterile.

`make integration-adopt-receipts` copies raw receipts of ancestors, never of HEAD, and copies a
portable companion plus compressed log only when the companion schema, raw-receipt digest, safe
flat log name and compressed/uncompressed log digests match exactly. A commit cannot carry a receipt of itself; portability is therefore always the
work of a descendant. A receipt left only under `.git/contabench/validate_receipts` is absent
from a fresh clone. That absence is a portability limitation, not proof that no run happened and
not proof of fabrication. Adoption does not copy mutable progress state, so the progress digest in
a portable companion is local corroboration only: a fresh clone cannot recompute that digest unless
the progress file is independently supplied. It is not required for raw-receipt/compressed-log
artifact integrity.

## Independent-verifier consumption

Run:

```bash
make validation-receipt-portability-check
make validation-receipt-portability-verify PACKAGE=data/integration/validate_receipts/<sha>.portable.json
```

`verify-file` exit 0 means artifact integrity only: schema, required-command binding,
raw-receipt digest and exact revision-2 raw/package restatement, safe flat
commit/attempt-bound compressed-log naming, compressed-log digest, decompressed digest/counts,
git commit/tree binding and non-overclaiming controls held.
It does **not** mean validation passed. Read `validation_rc` separately; a portable package of a
completed red run can be artifact-valid and validation-red.

Before consuming the evidence an independent verifier must:

1. recompute the raw receipt and compressed-log digests from the bytes consumed;
2. decompress the complete log and compare its uncompressed digest, byte count and line count;
3. bind commit and tree through git objects rather than filenames or prose;
4. read `scratch_clone` as exact source checkout plus recorder tools, never as sterile;
5. classify legacy raw receipts without environment capture as limited legacy evidence rather
   than as sterile, contaminated or fabricated evidence;
6. refuse any artifact that claims hosted, cryptographic, sterile or clean-room status.

## Committed manifest

`data/manifests/validation_receipt_portability.json` inventories the committed receipt files.
On the wave-19 lane tree the four pre-existing receipts are legacy revision-1 evidence: they are
committed and therefore portable as files, but they have no schema-bound environment capture and
no compressed complete-log companion. The manifest says so; it does not retroactively upgrade
them.

The inventory gate is pinned independently of that scan: `tests/test_validation_receipt_portability.py`
carries the exact accepted receipt commits, portable-package commits and committed file names. The
builder scans the directory because inventory construction is its function, but the test must not
treat the scan as its own expectation. D289 temporarily did so after adopting the third portable
red receipt; D290 discloses that weakening and restores exact pins. A future adoption must move the
pins deliberately in the same commit and say so in its decision entry.

The manifest cannot recover the wave-18 integrator receipt described by the wave-18 verifier:
that file is not present in this fresh checkout or in the wave-18 integrated tree. This lane
therefore hardens future adoption/consumption and honestly marks the existing inventory limited;
it does not fabricate or reconstruct the missing wave-18 local artifact.

## Never accepted as

Even a valid portable package is never accepted as hosted matrix evidence, cryptographic proof,
a sterile-environment result, evidence for another commit, or evidence that an interrupted or
timed-out attempt passed or failed validation. Hosted observations remain the separate CI
receipt chain. Heavyweight local preflights may use a green faithful receipt only as the narrow
local precondition they already document.
