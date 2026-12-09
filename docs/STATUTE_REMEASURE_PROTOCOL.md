# Statute-mutant re-measurement protocol

Written by `scripts/statute_remeasure_protocol.py --write` from the committed reports and git history; compared byte for byte by the same script without arguments. The data is `data/integration/statute_remeasure_protocol_wave21.json`. Do not edit by hand.

**State: prepared_not_executed.** The base is red: the runner's own precondition refuses a commit without a green exact validation receipt, and this protocol adds no way around it.

This document is not:

- a measurement: no mutant was planted and no pytest process was started to write it
- authorization to run: the heavyweight-authorization variable is set outside it, by an explicitly authorized lane
- an owner decision: issue-21-mutant-report-policy stays open and no adoption class is chosen
- a reading of the two wave-20 kills: the pin is not edited, relaxed or explained away
- validation of any commit

## 1. What it answers

| Quantity | Value | Read from |
|---|---|---|
| run commit of the committed report | `1257559e6af5d17e06a54602ce47bcb8892dacba` | data/manifests/statute_mutants_report.json |
| mutants, killed, survivors | 51, 51, 0 | data/manifests/statute_mutants_report.json |
| control failures in the committed report | 472 | data/manifests/statute_mutants_report.json |
| control failures in the previous report | 25 | git history, run of `09504a5` |
| of those, also on the present list | 25 | both reports |
| control failures new in the present report | 447 | both reports |
| journal run id; journal in the tree | `run-20261209T012424Z-2377113`; False | data/manifests/statute_mutants_report.json |
| tests said to stand and on a later control list (pinned at 0) | 2 | data/manifests/statute_report_adoption_history.json |

Not in the tree: a control-only rerun on the files of the report's run commit, serial, Python 3.12.16, through the script's own _prepare and pytest command gave 38 control failures; 434 of the committed list did not occur. Source: contabench wave-20 independent verifier report (session attachment, not in the tree). One run on one machine, uncommitted: evidence against the report's control list, not a replacement measurement and not an acceptance threshold of this protocol.

Pin: `tests/test_statute_mutants_report.py::test_committed_adoption_history_is_what_the_branch_gives_and_nothing_was_refuted`.

## 2. What each way out does to the pin

Read from git history by the adoption-history builder with the list of carried reports reordered; no test was run.

| Way out | Stand-in report? | On a later control list | Not listed | Pin holds |
|---|---|---|---|---|
| as committed | no | 2 | 0 | False |
| the report of the previous run is committed again in place of the present one | no | 2 | 0 | False |
| a report of a later commit is committed after the present one | yes | 2 | 0 | False |
| both of the above, in that order | yes | 2 | 0 | False |
| a new report of the present report's own run commit replaces it; the builder keeps one report for each run commit, the last committed | not simulated | depends on the measurement | depends on the measurement | depends on the measurement |

- **withdrawal alone clears the pin:** False
- **a later tree measurement alone clears the pin:** False
- **withdrawal then a later tree measurement clears the pin:** False
- **why:** the builder reads git history and keeps the last committed report of every run commit. The present report stays in history under its run commit whatever is committed after it, so the transition that carries the hits is read again on every later tree. Only a later committed report of that same run commit replaces it
- **deadlock:** the head cannot be measured while it is red (the runner requires a green exact validation receipt), and measuring the head would not clear the pin that makes it red. The current-tree measurement therefore cannot be the first step
- **stand in caveat:** rows marked stand_in show how reports are ordered and paired, not what a measurement would find

The last row holds when: the measurement: the pin holds when every test the previous report credits to a mutant fails again on that mutant, or is absent from the new control list and the row stopped at an earlier stage.

## 3. Phases

### P0-hold (everyone)

- **does:** nothing is measured. The red pin, the report and the history stay as committed
- **leaves when:** integration or the owner names the lane authorized to run P1 and the machine it runs on

### P1-baseline-reproduction (one explicitly authorized heavy lane on a quiet machine)

- **does:** one attempt under the attempt procedure below, on a clean clone of the target
- **precondition:** a green exact validation receipt of the target commit in the clone's receipt store, made or adopted through the receipt tooling; the runner checks it
- **asks:** does the committed control list reproduce on a quiet machine with everything retained
- **target:** `1257559e6af5d17e06a54602ce47bcb8892dacba` — the run commit of the report whose control list did not reproduce; the only target whose report can replace it in history
- **if valid and control equals the committed list:** the committed report is reproduced; the disturbance hypothesis is refuted; the pin stays red on evidence and goes to the owner with both bundles
- **if valid and control differs from the committed list:** the committed report is not reproduced by a retained, stable measurement; the new report is the candidate that replaces it
- **if any other class:** no conclusion; the committed report stays unreproduced and unreplaced

### P2-adopt-baseline (integration)

- **does:** pin-preview with the P1 report, then the adoption boundary below
- **if preview pin holds:** commit the report and the bundle record; rebuild followers through owning builders
- **if preview pin does not hold:** do not edit the pin. Commit nothing as a fix; the result is a second, retained measurement that says the same thing, and it goes to the owner

### P3-green-base (integration)

- **does:** `make validate-receipt` of the head that carries the adopted baseline
- **leaves when:** the receipt is green. A red or interrupted receipt stops the protocol here; P4 is refused by the runner

### P4-current-tree-measurement (one explicitly authorized heavy lane on a quiet machine)

- **does:** one attempt under the same attempt procedure
- **target:** not written here — the green integration head of P3, named by integration; deliberately not written here

### P5-adopt-current-tree (integration)

- **does:** pin-preview, the adoption boundary, then the post-run blocks of docs/STATUTE_MUTANT_RERUN_READINESS.md (freshness, adoption, checks)
- **leaves open:** owner acceptance (issue-21-mutant-report-policy)

## 4. One attempt

Order: `open-bundle` → `machine-preflight` → `watchdog-start` → `control-probe-before` → `measure-fresh` → `control-probe-after` → `watchdog-stop` → `close-bundle`.

On interruption: reopen-bundle, machine-preflight, then measure-resume in the same bundle; the attempt is then read as a whole by verify-bundle and a pause seen by the watchdog still makes it disturbed.

The blocks are parsed by `bash -n` in `selftest`. Blocks marked heavy start whole-suite pytest processes and are refused by the runner's own preconditions on a red base.

#### `open-bundle`

When: once for each attempt, in a clean clone of the target commit; STATUTE_REMEASURE_TOOL is a checkout that has this script.

```bash
set -euo pipefail
test -f "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py"
export STATUTE_REMEASURE_TARGET="$(git rev-parse --show-toplevel)"
export STATUTE_REMEASURE_COMMIT="$(git rev-parse HEAD)"
export STATUTE_REMEASURE_BUNDLE="$HOME/contabench-durable/statute-remeasure/$STATUTE_REMEASURE_COMMIT/attempt-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$STATUTE_REMEASURE_BUNDLE"/{run,tmp,journals,probes}
export TMPDIR="$STATUTE_REMEASURE_BUNDLE/tmp"
export CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR="$STATUTE_REMEASURE_BUNDLE/journals"
printf 'target_commit=%s\nbundle=%s\ntool_commit=%s\n' "$STATUTE_REMEASURE_COMMIT" "$STATUTE_REMEASURE_BUNDLE" "$(git -C "$STATUTE_REMEASURE_TOOL" rev-parse HEAD)" | tee "$STATUTE_REMEASURE_BUNDLE/context.txt"
test -z "$(git status --porcelain --untracked-files=no)"
UV_PYTHON=3.12 uv sync --locked --extra dev 2>&1 | tee "$STATUTE_REMEASURE_BUNDLE/run/uv-sync.console.log"
```

#### `reopen-bundle`

When: in a new shell that continues an attempt; the same bundle, never a new one.

```bash
set -euo pipefail
test -d "$STATUTE_REMEASURE_BUNDLE/journals"
export STATUTE_REMEASURE_TARGET="$(git rev-parse --show-toplevel)"
export STATUTE_REMEASURE_COMMIT="$(git rev-parse HEAD)"
grep -qx "target_commit=$STATUTE_REMEASURE_COMMIT" "$STATUTE_REMEASURE_BUNDLE/context.txt"
export TMPDIR="$STATUTE_REMEASURE_BUNDLE/tmp"
export CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR="$STATUTE_REMEASURE_BUNDLE/journals"
```

#### `machine-preflight`

When: after open-bundle, with the heavyweight-authorization variable already set by the authorized lane outside these blocks.

```bash
set -euo pipefail
python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py" machine-preflight --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE"
```

#### `watchdog-start`

When: before the first probe; it runs until watchdog-stop and never kills anything.

```bash
set -euo pipefail
nohup python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py" watchdog --bundle "$STATUTE_REMEASURE_BUNDLE" >>"$STATUTE_REMEASURE_BUNDLE/run/watchdog.console.log" 2>&1 &
printf '%s\n' "$!" | tee "$STATUTE_REMEASURE_BUNDLE/run/watchdog.pid"
```

#### `control-probe-before` (heavy)

When: before the measurement; one whole-suite pytest process.

```bash
set -euo pipefail
python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py" control-probe --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE" --label "pre-$(date -u +%Y%m%dT%H%M%SZ)"
```

#### `measure-fresh` (heavy)

When: the first runner process of an attempt.

```bash
# Not under `set -e`: the exit code is evidence and is written before the shell stops.
cd "$STATUTE_REMEASURE_TARGET"
attempt="$STATUTE_REMEASURE_BUNDLE/run/$(date -u +%Y%m%dT%H%M%SZ)-fresh"
set +e
env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py --fresh --jobs 1 --pytest-timeout-seconds 14400 --require-validation-receipt --require-heavy-authorization 2>&1 | tee "$attempt.console.log"
rc="${PIPESTATUS[0]}"
printf '%s\n' "$rc" | tee "$attempt.exit-code"
set -e
# Zero means a report was written, not that every mutant was killed.
test "$rc" -eq 0
```

#### `measure-resume` (heavy)

When: only to continue an interrupted attempt of the same content key, after reopen-bundle; an alternative to measure-fresh, never a second half.

```bash
# Not under `set -e`: the exit code is evidence and is written before the shell stops.
cd "$STATUTE_REMEASURE_TARGET"
attempt="$STATUTE_REMEASURE_BUNDLE/run/$(date -u +%Y%m%dT%H%M%SZ)-resume"
set +e
env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py --jobs 1 --pytest-timeout-seconds 14400 --require-validation-receipt --require-heavy-authorization --require-journal 2>&1 | tee "$attempt.console.log"
rc="${PIPESTATUS[0]}"
printf '%s\n' "$rc" | tee "$attempt.exit-code"
set -e
# Zero means a report was written, not that every mutant was killed.
test "$rc" -eq 0
```

#### `control-probe-after` (heavy)

When: after the runner exited zero and before any follower is rebuilt.

```bash
set -euo pipefail
test -z "$(git -C "$STATUTE_REMEASURE_TARGET" status --porcelain --untracked-files=no -- . ':!data/manifests/statute_mutants_report.json' ':!data/manifests/statute_mutants_freshness.json' ':!data/manifests/statute_mutants_report_origin.json')"
python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py" control-probe --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE" --label "post-$(date -u +%Y%m%dT%H%M%SZ)" --after-run
```

#### `watchdog-stop`

When: after the last probe.

```bash
set -euo pipefail
touch "$STATUTE_REMEASURE_BUNDLE/watchdog.stop"
while kill -0 "$(cat "$STATUTE_REMEASURE_BUNDLE/run/watchdog.pid")" 2>/dev/null; do sleep 1; done
```

#### `close-bundle`

When: after watchdog-stop, whatever the outcome; an attempt that failed is closed and kept like one that did not.

```bash
set -euo pipefail
cd "$STATUTE_REMEASURE_TARGET"
for f in data/manifests/statute_mutants_report.json data/manifests/statute_mutants_freshness.json; do install -D "$f" "$STATUTE_REMEASURE_BUNDLE/tree-artifacts/$f"; done
set +e
python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py" verify-bundle --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE"
printf '%s\n' "$?" | tee "$STATUTE_REMEASURE_BUNDLE/run/verify-bundle.exit-code"
set -e
(cd "$STATUTE_REMEASURE_BUNDLE" && find . -type f ! -name SHA256SUMS ! -path "./tmp/statute-mutant-*" -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
tar -C "$(dirname "$STATUTE_REMEASURE_BUNDLE")" --exclude="tmp/statute-mutant-*" -czf "$STATUTE_REMEASURE_BUNDLE.tar.gz" "$(basename "$STATUTE_REMEASURE_BUNDLE")"
sha256sum "$STATUTE_REMEASURE_BUNDLE.tar.gz" | tee "$STATUTE_REMEASURE_BUNDLE.tar.gz.sha256"
```

#### `pin-preview`

When: in the integration checkout, before the report of a valid attempt is committed there.

```bash
set -euo pipefail
python3 scripts/statute_remeasure_protocol.py pin-preview --candidate "$STATUTE_REMEASURE_BUNDLE/tree-artifacts/data/manifests/statute_mutants_report.json" | tee "$STATUTE_REMEASURE_BUNDLE/run/pin-preview.json"
```

Bundle layout:

| Path | Written by | Holds |
|---|---|---|
| `context.txt` | block open-bundle | target commit, bundle path, tool commit |
| `preflight.json` | machine-preflight | interpreter, lock hash, disk, load, foreign pytest processes, temp directories, runner preconditions |
| `watchdog.jsonl` | watchdog | one sample each interval: wall and monotonic clocks, load, free disk, pytest processes and their working directories |
| `probes/<label>/probe.json, stdout.txt, stderr.txt` | control-probe | one control-only run with the complete pytest output the runner discards |
| `journals/<key16>/<run_id>.jsonl, latest.json` | the runner, through its mirror variable | every journal byte: lifecycle entries, the control row and every mutant row |
| `tmp/` | the runner, through TMPDIR | the primary journal, journals moved aside by --fresh, and the tree copies while a pytest process runs |
| `run/<stamp>-<fresh\|resume>.console.log, .exit-code` | blocks measure-fresh and measure-resume | console output and exit code of each runner process |
| `tree-artifacts/` | block close-bundle | the report and its followers as the run and the builders wrote them |
| `verdict.json` | verify-bundle | the class of the attempt and every problem found |
| `SHA256SUMS` | block close-bundle | a hash of every file above |

## 5. Journal retention

- the mirror variable points into the bundle, so every journal byte is in the bundle the moment it is written
- TMPDIR points into the bundle, so the primary journal and any journal moved aside by --fresh are not in a shared /tmp
- no file of a bundle is deleted, edited or overwritten; a second attempt is a second bundle
- the bundle of every attempt is closed, hashed and archived whatever its class
- the report names its journal by run id; verify-bundle refuses a report whose control list or rows are not the journal's
- what is committed with an adopted report: the journal file, verdict.json, preflight.json, the probe records, SHA256SUMS and the archive's hash, under data/integration/statute_remeasure/<run commit>/<attempt>/; the archive itself is attached to the integration report when its size does not suit the tree
- a report whose journal cannot be produced is not adopted. The wave-20 report is in that state

## 6. Control baseline reproduction

- **why:** the runner makes one control run and discards pytest's output, so an inflated control list can neither be seen nor explained afterwards
- **probe:** control-probe calls the target runner's own _prepare and _pytest with no mutant, so the tree copy, command, deselections, environment and timeout are the runner's; it only keeps what the runner throws away
- **retained for each probe:** the failing node ids as the runner parses them; complete stdout and stderr; exit code, command line and child environment; start, end and interpreter
- **rule:** the control list in the journal equals, as a set, the list of every completed probe before and after the run
- **no tolerance:** one differing test makes the attempt invalid_control_unstable; the test is named, not averaged away
- **recorded, not required:** comparison against the committed report's control list and against the previous report's control list
- **expected and not asserted:** tests that need the git checkout the copy lacks, and byte gates of the mutated files, fail in any control; the count is whatever the stable probes give

## 7. Interpreter pinning

- **rule:** one interpreter for the probes, the run and any resume: the runner's content key includes the full Python version, so a patch-level change is a different content key and a resume with --require-journal refuses
- **pin:** `UV_PYTHON=3.12 uv sync --locked --extra dev` in the target clone; `.venv/bin/python` runs the runner
- **recorded by machine-preflight:** python -VV and the resolved interpreter path with its sha256; uv version; uv.lock sha256; sha256 of the installed distribution list; /usr/bin/git version (the child PATH is /usr/bin:/bin); kernel and OS release
- **reference:** the committed report records Python 3.12.16, the previous report 3.12.16
- **P1:** P1 uses the patch version the committed report records when uv can provide it; another patch version is recorded as a deviation that limits what a difference from the committed list can be attributed to, and does not void the measurement of that interpreter
- **not claimed:** nothing about other interpreters; the hosted jobs' interpreters are not measured by this protocol

## 8. Disk, timeouts and a quiet machine

- **free space floor:** 30 GiB on each of: the bundle; /tmp (pytest's own base directory: the runner fixes the child environment and does not pass TMPDIR on)
- **checked:** by machine-preflight before the start and by every watchdog sample; a sample below the floor while a phase runs makes the attempt disturbed
- **timeout:** 14400 s for each pytest process, 1 process at a time; interruption evidence, never a verdict and never a failed test
- **no overall deadline:** the watchdog observes and never kills; an operator who stops the runner has made an interruption, recorded as one
- **why a quiet machine:** the wave-20 measurement finished after a shared-worker pause, and the failures that did not reproduce cluster in tests that read the copied tree, git or generated files. The cause is unproven; the protocol removes the candidates instead of choosing one
- **candidate causes, none proven:** another worker's pytest sessions sharing /tmp/pytest-of-<user> with the measurement; a cleanup of /tmp while a phase ran; a machine pause or snapshot while a phase ran; disk exhaustion
- **required:** a machine no other worker, workflow agent or validation run uses for the whole attempt
- **required:** no cleanup job or manual cleanup of /tmp or of the bundle
- **required:** no pytest process other than the attempt's own, at preflight and in every watchdog sample
- **required:** one-minute load at most 1.0 at preflight
- **required:** no suspend, snapshot or sleep: on a session machine the operator keeps the session awake or uses a machine that does not sleep
- **detected by:** watchdog samples every 30 s; two consecutive samples more than 120 s apart by wall clock, while a phase ran, are read as a pause

## 9. Acceptance criteria

An attempt is `valid_measurement` when all of these hold.

| Id | Holds when | Checked by |
|---|---|---|
| A01 | the target clone is at the named commit with no tracked file changed, before and after | runner, verify-bundle |
| A02 | a green exact validation receipt and heavyweight authorization of that commit existed before the first pytest process | runner, control-probe, machine-preflight |
| A03 | the runner exited zero and the journal state is completed | verify-bundle |
| A04 | the report names the target commit, the journal's run id, one worker and the protocol's timeout | verify-bundle |
| A05 | the report's control list and rows are the journal's, and the rows are the script's mutants once each in script order | verify-bundle |
| A06 | at least one completed control probe before the run and one after it are in the bundle | verify-bundle |
| A07 | every completed probe gives the journal's control list as a set | verify-bundle |
| A08 | the probes, the preflight and the report name one Python version | verify-bundle |
| A09 | watchdog samples cover every phase from the first probe to the last with no gap read as a pause | verify-bundle |
| A10 | no sample shows a foreign pytest process or free space below the floor | verify-bundle |
| A11 | the bundle is closed: verdict.json, SHA256SUMS and the archive hash exist | block close-bundle |
| A12 | no probe or runner process of the attempt timed out or was interrupted without that being in the journal or probe record | verify-bundle |

Acceptance is not:

- a number of killed mutants: a survivor is a valid outcome
- a size of the control list: the list is whatever the stable probes give
- agreement with the committed report, the previous report or the verifier's rerun
- the pin holding: that is read after adoption and is not a property of the measurement
- owner acceptance (issue-21-mutant-report-policy)

## 10. Adoption boundary

- **a measuring lane may:** run one attempt when explicitly authorized, close and archive its bundle
- **a measuring lane may:** push a branch that holds the report and the bundle record as produced
- **a measuring lane may:** report the class and every problem verify-bundle found
- **a measuring lane may not:** call its report current-tree evidence of any commit but the one it ran on
- **a measuring lane may not:** edit the pin, the history, a row, a control list or a hash
- **a measuring lane may not:** rebuild integration followers or claim validation
- **integration adopts only when:** verify-bundle of the committed bundle record gives valid_measurement
- **integration adopts only when:** pin-preview output is kept in the bundle and read before the commit
- **integration adopts only when:** the report is committed byte for byte, with the origin file the adoption script describes when the run commit is not the adopting commit
- **integration adopts only when:** freshness, adoption, history and the readiness package are rebuilt by their builders, not typed
- **integration adopts only when:** the adopting head then gets its own `make validate-receipt`; the measurement does not validate it
- **what adoption may say:** a full control-plus-every-mutant measurement of the named commit, with its class, survivors and control failures; nothing about a later tree beyond what the adoption class of that tree says
- **the wave-20 report:** stays in history as committed. It is not deleted from history, not relabelled and not read around; it is superseded only by a retained valid measurement of the same run commit, or left standing with the pin red

## 11. Failure classification

| Class | When | Reading | Then |
|---|---|---|---|
| `refused_before_start` | the runner or a probe refused on a precondition before any measurement pytest process | not a measurement outcome and not incomplete evidence of one: nothing was measured | fix the precondition lawfully; never set the authorization variable or fabricate a receipt to pass it |
| `incomplete_interrupted` | a pytest timeout, a killed or dead runner, a machine stop, or no completed journal state | incomplete evidence: no verdict for any row that has no journal row, and no report | keep the bundle; resume only the same content key with --require-journal, or start a new attempt with --fresh; never delete the journal |
| `invalid_tree_moved` | the runner found a tracked file changed between start and end and wrote no report | not one measurement: the copies were made from different trees | keep the bundle; start a new attempt on a clean clone |
| `invalid_bundle_incoherent` | the report, the journal, the probes and the environment capture do not describe one run | not adoptable: provenance of the report cannot be shown from the bundle | keep everything; do not repair a file by hand; a new attempt is a new bundle |
| `invalid_disturbed` | the watchdog saw a pause, a foreign pytest process, a missing sample interval or a disk floor breach while a phase ran | completed but not adoptable: the wave-20 failure mode; rows may be wrong in either direction for the control and only towards missing tests for a mutant | keep the bundle and name the disturbed phases; start a new attempt on a quiet machine |
| `invalid_control_unstable` | the control list of the run differs from a control probe made before or after it | completed but not adoptable: which tests are byte gates is not established on this machine | keep the bundle; publish the differing tests by name; diagnose from the retained probe output before any new attempt |
| `valid_measurement` | none of the above | a full control-plus-every-mutant measurement of the exact target commit; survivors and control failures are outcomes to publish, not failures of the run | adopt under the adoption boundary; owner acceptance stays a separate question |

- classes are tested in the order listed and the first that applies is the class; every problem found is still listed
- an attempt that cannot be read (no journal, no exit code) is incomplete_interrupted, never valid and never a failure
- a disturbed or unstable attempt is not rerun into the same bundle and not averaged with another
- no class is a test failure, a mutant verdict or a validation outcome

## 12. Limits

- prepared on a red base and never executed end to end: the heavy blocks were parsed and their refusals exercised, not run
- the quiet-machine checks see pytest processes and clock gaps; they cannot prove that nothing else touched /tmp
- pytest's base directory stays under /tmp because the runner fixes the child environment; isolating it needs a change to the runner, which changes the content key and is not made here
- the runner still discards pytest output for mutant rows; only control probes retain it
- scripts, data files and documents tests read remain outside the report's hash scope
- the cause of the wave-20 control list is unproven and this protocol does not establish it
