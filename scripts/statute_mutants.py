"""Plant one statutory error at a time in a copy of the tree and record which tests notice.

`scripts/named_defects.py` plants defects in the scorer, the parser, the leak probe and the
generator seed. Nothing there touches a rate, a date boundary or a rounding rule of the engine.
This script does that: each mutant below changes one number, one comparison or one rounding mode
in `src/contabench/rules/` or `src/contabench/schema.py`.

A test that fails only because a file's bytes changed is not evidence that the behaviour is
pinned: after `make manifests` and a new RFB receipt it passes again. Those tests are found by
running a control mutant that only appends a comment to every mutated file; whatever fails there
is a byte gate (or a test that needs the git checkout the copy lacks) and is not counted as a kill.

Stage 1 runs the engine-facing test files on every mutant. Stage 2 re-runs the whole suite on
each mutant stage 1 did not kill, so "survived" means no test in the tree fails on behaviour.
Stage 2 also runs on a mutant that failed nothing in stage 1 except a regeneration gate (below).

    PYTHONPATH=src python scripts/statute_mutants.py            # writes the report (over an hour)
    PYTHONPATH=src python scripts/statute_mutants.py --check    # anchors and report staleness, no test run
    PYTHONPATH=src python scripts/statute_mutants.py --only M13,M20   # stage 1 only, no report

The full run starts one pytest process at a time (`--jobs` raises that) and is not part of
`make validate`. Every decided mutant is appended to a journal outside the tree, keyed by the
content of the tracked files, so a run that is stopped resumes where it was as long as no
tracked file changed. Lifecycle entries before and after each pytest process make a timeout or
killed process visible even when no measurement row completed; the same bytes are mirrored under
the machine's durable contabench journal directory, and a live-process lock refuses a parallel
runner of the same content key. The controlled full-run path additionally requires an exact green
`make validate` receipt of HEAD and an explicit heavyweight-authorization environment value naming
that same commit; either refusal happens before a measurement pytest process starts. Those are
operational execution controls, not owner acceptance of an outcome. `--fresh` starts a new measurement by moving an old same-key
journal aside, never by deleting it. A pytest timeout is interruption evidence, never a mutant
verdict or completion. The bound is `--pytest-timeout-seconds` (default 3600) and a completed
report records the bound it used.

Some tests are never run on a mutant and so can never count as a kill: the anchor test, which
fails on every mutant by construction; the Guard G-b test that generated `test_frozen` items
until D058 (the tree no longer has a test of that name; it stays deselected in case one returns);
and the tests that read the report or the recheck file (`REPORT_TESTS`), which say what a run
found and nothing about the engine. One name of `REPORT_TESTS` is no longer a test of the tree:
the check of the recheck file moved into `tests/test_statute_mutants_report.py` (D106), a whole
file of the same list, and its old name stays deselected in case a test of that name returns. Run on a copy, those would judge the committed file of the
run before, and a run made while that file was behind would record them as control failures.
The report names all of them under `tests_not_run`.

A second kind of test is not found by the control: one that compares a committed manifest with
what the tree regenerates (`REGENERATION_GATES`). It fails on any change of generated output
and passes again after the manifest is rebuilt, so it pins no particular number. Such a failure
is still counted in `n_killed_by_behaviour_test`, but a mutant that fails nothing else is listed
under `killed_only_by_regeneration_gate`: no test states the rule it breaks. The
whole suite is run on such a mutant before it is listed (`decided_at` is `full_suite`), so the
list is of the whole suite and not of the engine-facing files alone. A test outside those files
that fails on such a mutant is in the row; whether it states a rule or is one more comparison
with committed output is read from the test, and a comparison is added to `REGENERATION_GATES`.
Adding one after a run changes the summary and no row (`--summarise`): the added tests are
outside the engine-facing files, so they cannot change which mutants stage 2 ran on.

`--recheck` is for tests added after a run. It plants each survivor of the committed report
again, runs the engine-facing files with a control of its own, and writes what now fails under
`recheck_of_survivors`. The rows of the run are left as they are.

`--regeneration-only` is for the mutants the committed report lists under
`killed_only_by_regeneration_gate`. It plants each of them again in the current tree and runs the
engine-facing files with the regeneration gates deselected, so a failure it records is a test
that states a rule. It writes `data/manifests/statute_mutants_regeneration_only.json` and leaves
the report alone. It is not a new run: the other mutants are not planted, the files outside
`ENGINE_TESTS` are not run, and it does not make a stale report current. When the report lists
no such mutant it plants nothing, starts no pytest process and writes nothing. The file names
the report it read by hash and is stale once that report is replaced; beside a report that lists
no such mutant it is a leftover of an earlier report and `--check` says to delete it (D074's
reversal clause).

What `--regeneration-only` writes does not depend on what its file held before (D106). The copy
of the tree each of its pytest runs is made in does not hold the file; the mode refuses to start
while a test file it runs refers to the file in code (`recheck_readers`); the tests that check
the file are in `RECHECK_CHECK_FILES`, outside `ENGINE_TESTS`, and so are not run; and the file
is built from the report's bytes and the pytest outcomes alone (`regeneration_only_manifest`),
which refuses an outcome that is not a test of a file the mode ran, is a test it deselected, or
is not a test at all (a pytest process that did not end as a test run). The line printed for a
mutant while the mode runs says `NOT DECIDED` for such an outcome, not `killed`. The file carries
`schema_version` 2. Before that the check was a test of an engine-facing file: it failed in the
control whenever the file was behind the report, and the file written then recorded that failure
and was not what a second run writes. `regeneration_only_problems` says why a file is not one
this script wrote for a report; a file without the key is version 1 and is refused.

The report is evidence about the files whose hashes it records: the mutated files, and since
D089 every tracked file under `src/contabench/` and `tests/` (`suite_file_sha256`), because a
row is a list of tests that failed and a test added, changed or removed after the run is not in
it. `--check` exits 1 when the mutant list or any of those files has changed since, and names
what changed; a report that records no suite hashes cannot be shown current and is reported
stale. What is still not compared: the scripts, data files and documents some tests read. A
change there can move a row too, and `--check` says so every time it calls a report current.
`tests/test_statute_mutants_report.py` fails only when the mutant list has changed: a gate on
the suite hashes would fail on every commit that adds a test, and the run takes over an hour.

One kind of change does not make a report stale (D105): a change to a test file that the run
deselected as a whole (`NEVER_RUN_FILES`, today `tests/test_statute_mutants_report.py`). No test
of such a file is in any row or in the control, so a row cannot name one, and the file reads the
report: under the rule of D089 the commit that records a run could not update the tests of the
report without making the report stale in the same commit. `--check` names such a change every
time and does not call it stale. It is stale again if the file no longer parses (pytest would
stop at collection on every copy), if the report does not say the run left the file out, or if
this script no longer leaves it out. A file of which one test is deselected by name is not
exempt.

`--freshness` writes `data/manifests/statute_mutants_freshness.json`: the report's hash, the
commit it names, which hashed files differ from the tree and of which kind, and what the origin
file says if the report was imported. It starts no test. It is a statement about the tree it is
committed with; `--check` exits 1 when it is not what the tree gives, and `make validate` does
not run `--check`. `data/manifests/statute_mutants_report_origin.json` is written by hand when a
report was not produced by a run of the lane that commits it; it names the report by hash, and
`--check` says to delete it once the report is replaced.

No model is called and no network is used.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:  # not on every platform; the record then says the CPU time was not read
    import resource
except ImportError:  # pragma: no cover
    resource = None

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/manifests/statute_mutants_report.json"
FRESHNESS = ROOT / "data/manifests/statute_mutants_freshness.json"
ORIGIN = ROOT / "data/manifests/statute_mutants_report_origin.json"
RECHECK_REL = "data/manifests/statute_mutants_regeneration_only.json"
REGENERATION_ONLY = ROOT / RECHECK_REL
# Version of the file `--regeneration-only` writes. 1 (no `schema_version` key): the test that
# checked the file was among the tests run. 2: it is not, and the copies do not hold the file.
REGENERATION_ONLY_SCHEMA = 2
# The test files that may refer to the recheck file. Neither is in ENGINE_TESTS. The first holds
# the check of the committed file and is never run on a mutant (`REPORT_TESTS`); the second
# builds files of its own and reads no committed one.
RECHECK_CHECK_FILES = (
    "tests/test_statute_mutants_report.py",
    "tests/test_regeneration_only_manifest.py",
)
# The file whose tests state the rules of the mutants once caught only by a regeneration gate.
RULE_TEST_FILE = "tests/test_regeneration_only_mutants.py"
# How code refers to the recheck file: its name in a string, or one of these names of this script.
RECHECK_FILE_STEM = "statute_mutants_regeneration_only"
RECHECK_NAMES = (
    "REGENERATION_ONLY",
    "RECHECK_REL",
    "regeneration_only_staleness",
    "regeneration_only_problems",
)

TRANSITION = "src/contabench/rules/transition.py"
TABLES = "src/contabench/rules/tables.py"
ISS = "src/contabench/rules/iss.py"
SIMPLES = "src/contabench/rules/simples.py"
CODING = "src/contabench/rules/fiscal_coding.py"
SCHEMA = "src/contabench/schema.py"
MUTATED_FILES = (TRANSITION, TABLES, ISS, SIMPLES, CODING, SCHEMA)

# Test files that exercise the engine. Stage 2 runs everything, so this list only saves time.
ENGINE_TESTS = (
    "tests/test_rules_and_invariants.py",
    "tests/test_rate_consistency.py",
    "tests/test_simples_official_examples.py",
    "tests/test_t2_stepdown.py",
    "tests/test_is_in_icms_base.py",
    "tests/test_transition_components.py",
    "tests/test_rfb_receipt.py",
    "tests/test_rfb_alignment.py",
    "tests/test_conventions_and_agents.py",
    "tests/test_adversarial_validation.py",
    "tests/test_statute_corpus.py",
    "tests/test_tipi_ipi_check.py",
    "tests/test_prompt_contract.py",
    "tests/test_loss_and_calibration.py",
    "tests/test_statute_mutants.py",
    "tests/test_regeneration_only_mutants.py",
)

# (id, file, kind, what the mutant says, anchor that must occur exactly once, replacement)
MUTANTS: tuple[tuple[str, str, str, str, str, str], ...] = (
    # --- transition calendar and rates (T6, T7, T1 from 2027, T3-Opt) ---
    ("M01", TRANSITION, "rate", "cumulative PIS/COFINS 3.65% becomes 4.65%", 'PIS_COFINS_CUM = Decimal("0.0365")', 'PIS_COFINS_CUM = Decimal("0.0465")'),
    ("M02", TRANSITION, "rate", "2026 CBS test rate 0.9% becomes 0.8%", 'TEST_CBS_2026 = Decimal("0.009")', 'TEST_CBS_2026 = Decimal("0.008")'),
    ("M03", TRANSITION, "rate", "2027-2028 state IBS 0.05% becomes 0.10%", 'TEST_IBS_UF_2027_2028 = Decimal("0.0005")', 'TEST_IBS_UF_2027_2028 = Decimal("0.001")'),
    ("M04", TRANSITION, "rate", "2027-2028 CBS is not reduced by 0.1 point", 'CBS_2027_2028_REDUCER = Decimal("0.001")', 'CBS_2027_2028_REDUCER = Decimal("0.000")'),
    ("M05", TRANSITION, "rate", "ICMS/ISS proportion in 2030 is 0.85, not 8/10", '2030: Decimal("0.80"),', '2030: Decimal("0.85"),'),
    ("M06", TRANSITION, "rate", "ICMS/ISS proportion in 2032 is 0.50, not 6/10", '2032: Decimal("0.60"),', '2032: Decimal("0.50"),'),
    ("M07", TRANSITION, "rate", "IBS factor in 2031 is 0.35, not the declared 0.30", '2031: Decimal("0.30"),', '2031: Decimal("0.35"),'),
    ("M08", TRANSITION, "boundary", "ICMS/ISS step-down starts in 2030, not 2029", "    if year <= 2028:\n        return Decimal(\"1.00\")\n", "    if year <= 2029:\n        return Decimal(\"1.00\")\n"),
    ("M09", TRANSITION, "boundary", "PIS/COFINS is still charged in 2027", "PIS_COFINS_CUM)\n        if year <= 2026\n", "PIS_COFINS_CUM)\n        if year <= 2027\n"),
    ("M10", TRANSITION, "boundary", "Imposto Seletivo starts in 2026, not 2027", "        if year >= 2027\n        else Decimal(\"0.00\")\n    )\n    is_brl", "        if year >= 2026\n        else Decimal(\"0.00\")\n    )\n    is_brl"),
    ("M11", TRANSITION, "boundary", "IPI is still charged in 2027 outside the Zona Franca", "legacy_ipi_rate if (year <= 2026 or is_zfm)", "legacy_ipi_rate if (year <= 2027 or is_zfm)"),
    ("M12", TRANSITION, "boundary", "the IBS/CBS credit rule applies from 2026, not 2027", "    elif year >= 2027:\n        if not prior_extinguished:", "    elif year >= 2026:\n        if not prior_extinguished:"),
    ("M13", TRANSITION, "rounding", "Imposto Seletivo rounds half-up, not half-even", "is_brl = q_fiscal(q_fiscal(v_net) * is_rate)", "is_brl = q_brl(q_fiscal(v_net) * is_rate)"),
    ("M14", TRANSITION, "rounding", "CBS rounds half-up, not half-even", "cbs_hl = q_fiscal(vat_base * cbs_eff_pp / 100)", "cbs_hl = q_brl(vat_base * cbs_eff_pp / 100)"),
    ("M15", TRANSITION, "rule", "the 2026 offset is not capped at the PIS/COFINS due", "compensation_2026 = min(cbs_cash + ibs_cash, pis_cofins_brl)", "compensation_2026 = cbs_cash + ibs_cash"),
    ("M16", TRANSITION, "rule", "ICMS stays in the PIS/COFINS amount base (Tema 69 ignored)", 'pc_base = p_por_dentro * (Decimal("1") - eff_sub_rate) if op_kind == "goods" else p_por_dentro', "pc_base = p_por_dentro"),
    ("M17", TRANSITION, "boundary", "the 2026 waiver also applies in 2027", "    elif year == 2026:\n        regime_era", "    elif year in (2026, 2027):\n        regime_era"),
    # --- rounding policy ---
    ("M18", SCHEMA, "rounding", "q_fiscal (CBS/IBS/IS) rounds half-up", "return value.quantize(CENT, rounding=ROUND_HALF_EVEN)", "return value.quantize(CENT, rounding=ROUND_HALF_UP)"),
    ("M19", SCHEMA, "rounding", "q_brl (legacy taxes) rounds half-even", "return value.quantize(CENT, rounding=ROUND_HALF_UP)", "return value.quantize(CENT, rounding=ROUND_HALF_EVEN)"),
    # --- ISS (T4, T5) ---
    ("M20", ISS, "rate", "ISS floor is 1%, not 2%", 'ISS_FLOOR = Decimal("0.02")', 'ISS_FLOOR = Decimal("0.01")'),
    ("M21", ISS, "boundary", "ISS is extinct from 2032, not 2033", "    if as_of >= date(2033, 1, 1):", "    if as_of >= date(2032, 1, 1):"),
    ("M22", ISS, "rule", "every service export is exempt, result abroad or not", "        exempt = result_abroad\n", "        exempt = True\n"),
    ("M23", ISS, "rate", "Simples provider that omits its rate is withheld at 2%, not 5%", "            applied_rate = ISS_CEILING\n", "            applied_rate = ISS_FLOOR\n"),
    ("M24", ISS, "rule", "mandatory withholding is never required", "    withholding = service.mandatory_withholding\n", "    withholding = False\n"),
    # --- Simples Nacional tables and thresholds (T3) ---
    ("M25", TABLES, "rate", "Anexo III band 2 deduction 9,360 becomes 9,630", 'Decimal("9360")', 'Decimal("9630")'),
    ("M26", TABLES, "rate", "Anexo V band 6 deduction 540,000 becomes 504,000", 'Decimal("540000")', 'Decimal("504000")'),
    ("M27", TABLES, "rate", "Anexo IV band 6 deduction 828,000 becomes 882,000", 'Decimal("828000")', 'Decimal("882000")'),
    ("M28", TABLES, "rate", "Anexo II band 5 deduction 85,500 becomes 87,300", 'Decimal("85500")', 'Decimal("87300")'),
    ("M29", SIMPLES, "rate", "Fator R threshold 0.28 becomes 0.25", 'FATOR_R_THRESHOLD = Decimal("0.28")', 'FATOR_R_THRESHOLD = Decimal("0.25")'),
    ("M30", SIMPLES, "boundary", "Fator R exactly 0.28 goes to Anexo V", '"III" if fator_r >= FATOR_R_THRESHOLD else "V"', '"III" if fator_r > FATOR_R_THRESHOLD else "V"'),
    ("M31", SIMPLES, "boundary", "RBT12 exactly on a band limit goes to the next band", "(b for b in bands if rbt12 <= b.upper_rbt12)", "(b for b in bands if rbt12 < b.upper_rbt12)"),
    ("M32", SIMPLES, "boundary", "RBT12 of exactly 3,600,000 exceeds the sublimit", "exceeds_sublimite = rbt12 > SUBLIMITE_BRL", "exceeds_sublimite = rbt12 >= SUBLIMITE_BRL"),
    ("M33", SIMPLES, "boundary", "the 2027 window shift starts on 2027-02-01", "WINDOW_SHIFT_FROM = date(2027, 1, 1)", "WINDOW_SHIFT_FROM = date(2027, 2, 1)"),
    ("M34", SIMPLES, "rate", "Anexo IV CPP outside the DAS is 22%, not 20%", 'ANEXO_IV_CPP_RATE = Decimal("0.20")', 'ANEXO_IV_CPP_RATE = Decimal("0.22")'),
    ("M35", SIMPLES, "rule", "export revenue still pays the IPI share of the DAS", 'bucket_rate({"ICMS", "ISS", "PIS", "COFINS", "IPI"} | vat_2027)', 'bucket_rate({"ICMS", "ISS", "PIS", "COFINS"} | vat_2027)'),
    ("M36", SIMPLES, "rule", "revenue under ICMS substitution still pays the ICMS share", 'das_st = rpa_st * bucket_rate({"ICMS"})', "das_st = rpa_st * bucket_rate(set())"),
    ("M37", SIMPLES, "rate", "the ISS share of the DAS is capped at 4%, not 5%", 'ISS_CAP_RATE = Decimal("0.05")', 'ISS_CAP_RATE = Decimal("0.04")'),
    # --- ICMS rates and fiscal coding (T2) ---
    ("M38", TABLES, "rate", "interstate ICMS from the South/Southeast is 8%, not 7%", 'return Decimal("0.07")', 'return Decimal("0.08")'),
    ("M39", TABLES, "rate", "interstate ICMS on imported content is 5%, not 4%", 'return Decimal("0.04")', 'return Decimal("0.05")'),
    ("M40", TABLES, "rule", "Espírito Santo counts as a 7% origin", '{"SP", "RJ", "MG", "PR", "SC", "RS"}', '{"SP", "RJ", "MG", "PR", "SC", "RS", "ES"}'),
    ("M41", TABLES, "rate", "Paraná internal ICMS 19.5% becomes 19%", '"PR": Decimal("0.195")', '"PR": Decimal("0.19")'),
    ("M42", CODING, "boundary", "PIS/COFINS CST is extinct from 2026, not 2027", '    if as_of >= date(2027, 1, 1):\n        cst_pis_cofins = "NA_EXTINCT"', '    if as_of >= date(2026, 1, 1):\n        cst_pis_cofins = "NA_EXTINCT"'),
    ("M43", CODING, "boundary", "CST-IBS/CBS starts in 2027, not 2026", "    if as_of >= date(2026, 1, 1):\n        if is_export:", "    if as_of >= date(2027, 1, 1):\n        if is_export:"),
    ("M44", CODING, "boundary", "DIFAL is still required in 2033", "(not recipient_contribuinte) and icms_in_force", "(not recipient_contribuinte)"),
    # --- NFS-e audit (T5) ---
    ("M45", CODING, "boundary", "NFS-e IBS/CBS group mandatory from 2026-11-01, not 2026-10-01", "date(2027, 1, 1) if is_simples else date(2026, 10, 1)", "date(2027, 1, 1) if is_simples else date(2026, 11, 1)"),
    ("M46", CODING, "boundary", "Simples NFS-e IBS/CBS group mandatory from 2027-02-01", "date(2027, 1, 1) if is_simples else date(2026, 10, 1)", "date(2027, 2, 1) if is_simples else date(2026, 10, 1)"),
    ("M47", CODING, "boundary", "the below-floor defect code is still used in 2029", "not service.floor_exception and as_of.year < 2029", "not service.floor_exception and as_of.year < 2030"),
    ("M48", CODING, "rule", "the floor exception of 7.02, 7.05 and 16.01 is ignored", 'declared_aliq < Decimal("0.02") and not service.floor_exception and', 'declared_aliq < Decimal("0.02") and'),
    ("M49", CODING, "rate", "missing IBS/CBS group adds 10% of the value, not 8.8%", 'exposure_brl += q_brl(val * Decimal("0.088"))', 'exposure_brl += q_brl(val * Decimal("0.10"))'),
    ("M50", CODING, "rule", "a rate above 5% is not given the ceiling code", '        elif declared_aliq > Decimal("0.05"):\n            defects.append("ISS_ABOVE_5PCT_CEILING")\n', ""),
    ("M51", CODING, "rule", "a wrong CST-IBS/CBS on the NFS-e is not a defect", 'if str(grupo_ub.get("CST")) != expected_cst:', "if False:"),
)

ANCHOR_TEST = "tests/test_statute_mutants.py::test_every_mutant_anchor_occurs_exactly_once"
# Built `test_frozen` items until D058 replaced it with a test that builds none. It is no
# longer a test of the tree; the name stays deselected so that a run stays on dev and val_cal
# if a test of that name returns.
FROZEN_TEST = (
    "tests/test_determinism_and_leakage.py::test_guard_gb_zero_overlap_and_minhash_below_half"
)
# Read the report or the recheck file a run writes. On a copy they would judge the file of the
# run before; they state nothing about the engine. The first entry is a whole file. The second
# checked the recheck file until D106 moved that check into the first; it is no longer a test of
# the tree and stays deselected by name, as FROZEN_TEST does, so that the set is the one the
# committed report was run with.
RECHECK_TEST = (
    "tests/test_regeneration_only_mutants.py::"
    "test_recheck_names_a_test_of_this_file_for_every_regeneration_only_mutant"
)
REPORT_TESTS = ("tests/test_statute_mutants_report.py", RECHECK_TEST)
TESTS_NOT_RUN = (ANCHOR_TEST, FROZEN_TEST, *REPORT_TESTS)
TESTS_NOT_RUN_WHY = {
    ANCHOR_TEST: "fails on every mutant by construction",
    FROZEN_TEST: "generated test_frozen items until D058; not a test of this tree, deselected by name",
    REPORT_TESTS[0]: "reads the report or the recheck file a run writes",
    RECHECK_TEST: (
        "read the recheck file until D106 moved the check to tests/test_statute_mutants_report.py; "
        "not a test of this tree, deselected by name"
    ),
}
# Test files deselected as a whole: no test of theirs is run on a mutant or in the control.
NEVER_RUN_FILES = tuple(entry for entry in TESTS_NOT_RUN if "::" not in entry)
NEVER_RUN_WHY = (
    "every test of the file was deselected in the control and on every mutant, so no row and no "
    "control failure can name one; the file still has to parse, since pytest collects it"
)
# Every tracked file under these is hashed into the report; a change makes it stale.
SUITE_DIRS = ("src/contabench", "tests")
NOT_COMPARED = (
    "scripts, data files and documents that tests read are not hashed; a change there can move "
    "a row and --check does not see it"
)
PYTEST_TIMEOUT_S = 3600
RUN_META_KEY = "_run_meta"
LAST_INTERRUPTION_KEY = "_last_interruption"
JOURNAL_META_SCHEMA = "contabench.statute_mutant_run_journal_meta.v1"
JOURNAL_ATTEMPT_SCHEMA = "contabench.statute_mutant_pytest_attempt.v1"
MIRROR_ENV = "CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR"
# A full control-plus-every-mutant measurement is a heavyweight use of a shared machine.  The
# controlled execution blocks require this variable to name the exact HEAD commit.  That is an
# operational authorization control only: it is not owner acceptance of any measurement outcome.
HEAVY_ENV = "CONTABENCH_STATUTE_MUTANTS_HEAVY_COMMIT"
# What a run keeps of its control, so that the control list can be derived again from retained
# bytes and the run repeated: `scripts/statute_control_evidence.py` holds a report to it.
CONTROL_EVIDENCE_SCHEMA = "contabench.statute_control_evidence.v1"
CONTROL_EVIDENCE_KEY = "control_evidence"
CONTROL_EVIDENCE_DIR = "data/manifests/statute_mutant_control_evidence"
CONTROL_KEY = "control"
CONTROL_REPLICATE_KEY = "control_replicate"
CONTROL_PHASES = (CONTROL_KEY, CONTROL_REPLICATE_KEY)
EVIDENCE_PREFIX = "_evidence:"
ROWS_COMPLETE_STATE = "rows_complete_report_pending"
CONTROL_NOT_REPRODUCED_STATE = "completed_control_not_reproduced"


class PytestTimeout(TimeoutError):
    """A pytest invocation hit its resource bound. This is never a test verdict."""

    def __init__(self, tree: Path, timeout_seconds: int):
        self.tree = tree
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"pytest did not finish in {timeout_seconds}s in {tree}; rerun to resume"
        )
# Compare a committed file with what the tree regenerates; fail on any change of generated output.
# The first two are in the engine-facing files and decide which mutants go to stage 2. The rest
# are outside those files and were read after the full run that first reached them: on every
# mutant where one failed, the assertion that failed was the comparison with committed bytes
# (a manifest, the review pack, a result file replayed from the tree's own floors). None of
# them names a rate, a date or a rounding mode.
REGENERATION_GATES = (
    "tests/test_transition_components.py::test_committed_manifest_is_what_dev_and_val_cal_regenerate_to",
    "tests/test_statute_mutants.py::test_adversarial_audit_manifest_is_what_dev_and_val_cal_recount_to",
    "tests/test_arm_harnesses.py::test_committed_manifest_is_what_this_tree_computes",
    "tests/test_heldout.py::test_committed_manifest_is_current_and_holds_no_item_content",
    "tests/test_index_leak_audit.py::test_the_manifest_is_what_the_script_counts_on_this_tree",
    "tests/test_item_subsets.py::test_committed_manifest_is_current_and_holds_no_item_content",
    "tests/test_item_subsets.py::test_manifest_subsets_are_the_ones_the_sampler_returns",
    "tests/test_replay.py::test_a_planted_wrong_number_in_a_summary_fails",
    "tests/test_replay.py::test_untouched_copy_reproduces_every_artifact",
    "tests/test_review_hardening.py::test_every_negative_control_holds_and_the_committed_file_is_current",
    "tests/test_review_hardening.py::test_kit_checksums_archive_and_committed_block_agree",
    "tests/test_review_hardening.py::test_registered_orders_pass_the_audit_and_the_audit_is_committed",
    "tests/test_review_pack.py::test_committed_pack_is_what_this_tree_builds",
    "tests/test_review_pack.py::test_population_is_the_hashed_dev_split",
    "tests/test_t7_nulls_and_sampler.py::test_committed_design_manifest_is_current_and_readme_quotes_it",
)
# Only these can end stage 1 without a stated rule; the others are not in ENGINE_TESTS.
STAGE1_REGENERATION_GATES = REGENERATION_GATES[:2]
COMMENT = "\n# statute_mutants control: bytes change, behaviour does not\n"


def mutants_sha256() -> str:
    return hashlib.sha256(json.dumps(MUTANTS).encode("utf-8")).hexdigest()


def anchors_apply(root: Path = ROOT) -> list[str]:
    """Ids of mutants whose anchor does not occur exactly once or whose replacement is a no-op."""
    bad = []
    for mid, rel, _kind, _what, anchor, repl in MUTANTS:
        text = (root / rel).read_text(encoding="utf-8")
        if text.count(anchor) != 1 or anchor == repl:
            bad.append(mid)
    return bad


def execution_precondition_problems(
    head: str,
    heavy_value: str | None,
    validation_refusal: str | None,
    *,
    require_validation: bool,
    require_heavy: bool,
    tracked_lines: list[str] | None = None,
) -> list[str]:
    """Why controlled execution preconditions refuse, before any pytest process starts."""
    problems = []
    if tracked_lines:
        problems.append(
            "the tracked tree is not clean before the measurement; exact validation evidence names the clean commit, not these changes"
        )
    if require_validation and validation_refusal is not None:
        problems.append(f"exact validation receipt of this commit is not green evidence: {validation_refusal}")
    if require_heavy:
        if not heavy_value:
            problems.append(
                f"heavyweight authorization is absent: set {HEAVY_ENV} to the exact target commit only in an explicitly authorized heavy lane"
            )
        elif heavy_value != head:
            problems.append(
                f"heavyweight authorization names another commit than HEAD ({head})"
            )
    return problems


def head_commit(root: Path = ROOT) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def validation_receipt_refusal(head: str, root: Path = ROOT) -> str | None:
    """Why the local exact validate receipt does not green-light this commit, or None."""
    try:
        spec = importlib.util.spec_from_file_location(
            "integration_gate_for_statute_precondition", root / "scripts/integration_gate.py"
        )
        if spec is None or spec.loader is None:
            return "the validation receipt machinery could not be loaded"
        integration_gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(integration_gate)
        cfg = integration_gate.gate_config(root)
        return integration_gate.receipt_refusal(
            root, head, integration_gate.receipts_dir(root), cfg["required_command"]
        )
    except (OSError, ValueError, KeyError, ImportError) as exc:
        return f"the validation receipt could not be read: {exc}"


def tracked_status_lines(root: Path = ROOT) -> list[str]:
    return subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()


def _tracked_files(root: Path = ROOT) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=root, check=True, capture_output=True, text=True
    ).stdout
    return [line for line in out.splitlines() if line and (root / line).is_file()]


def suite_files(root: Path = ROOT) -> list[str]:
    """The files a row depends on that are hashed: tracked files under `SUITE_DIRS`.

    Outside a git checkout (a copy made for a mutant, a test's directory) every file under
    those directories counts, bytecode caches excepted.
    """
    if (root / ".git").exists():
        rels = _tracked_files(root)
    else:
        rels = [
            path.relative_to(root).as_posix()
            for top in SUITE_DIRS
            for path in (root / top).rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        ]
    return sorted(r for r in rels if r.startswith(tuple(top + "/" for top in SUITE_DIRS)))


def suite_file_sha256(root: Path = ROOT) -> dict[str, str]:
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in suite_files(root)}


def _git_state() -> dict[str, object]:
    """The commit the run was made on, and the tracked files that differed from it."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout

    changed = [line[3:] for line in git("status", "--porcelain", "--untracked-files=no").splitlines()]
    return {"commit": git("rev-parse", "HEAD").strip(), "tracked_files_changed": sorted(changed)}


def _copy_tree(dest: Path) -> None:
    for rel in _tracked_files():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    # The mutant list under test is this file, tracked or not.
    (dest / "scripts").mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__), dest / "scripts" / Path(__file__).name)
    for own_test in (
        "tests/test_statute_mutants.py",
        "tests/test_regeneration_only_mutants.py",
        *RECHECK_CHECK_FILES,
    ):
        if (ROOT / own_test).exists():
            shutil.copyfile(ROOT / own_test, dest / own_test)


def failed_nodes(stdout: str, stderr: str, returncode: int) -> list[str]:
    """Node ids a pytest process reported as failed or in error, read from its own output."""
    failed = []
    for line in stdout.splitlines():
        if line.startswith(("FAILED ", "ERROR ")):
            failed.append(line.split(" ", 1)[1].split(" - ", 1)[0].strip())
    if returncode not in (0, 1):
        failed.append(f"pytest exited {returncode}: {stdout[-300:]}{stderr[-300:]}")
    return sorted(set(failed))


def _clocks() -> dict[str, float | None]:
    """Three clocks read together: wall time, monotonic time, and time including suspension."""
    boot = getattr(time, "CLOCK_BOOTTIME", None)
    return {
        "wall": time.time(),
        "monotonic": time.monotonic(),
        "boottime": time.clock_gettime(boot) if boot is not None else None,
    }


def _other_pytest_processes() -> int | None:
    """Pytest processes of other trees visible on this machine; None where /proc is absent."""
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    count = 0
    for entry in proc.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            words = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if b"pytest" in words or any(w.endswith(b"/pytest") for w in words[:2]):
            count += 1
    return count


def machine_observation() -> dict[str, object]:
    """What can be read of the machine at one instant. A record, not a judgement of quietness."""
    try:
        load = [round(value, 2) for value in os.getloadavg()]
    except OSError:
        load = None
    shared_tmp = Path(tempfile.gettempdir())
    return {
        "observed_at": _utc_now(),
        "load_average_1_5_15": load,
        "other_pytest_processes": _other_pytest_processes(),
        "pytest_base_temp_roots_in_the_shared_temp_dir": sorted(
            path.name for path in shared_tmp.glob("pytest-of-*")
        ),
    }


def measurement_environment() -> dict[str, object]:
    """The interpreter and machine a measurement ran on. No host name and no user name."""
    try:
        pytest_version = importlib.metadata.version("pytest")
    except importlib.metadata.PackageNotFoundError:
        pytest_version = None
    lock = ROOT / "uv.lock"
    return {
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "pytest": pytest_version,
        "uv_lock_sha256": _sha256(lock) if lock.is_file() else None,
        "temp_dir": tempfile.gettempdir(),
        "temp_dir_is_passed_to_pytest": False,
        "temp_dir_note": (
            "the pytest processes are given PYTHONPATH, PATH and HOME only, so pytest's base "
            "temporary directory is the machine's shared one; other pytest processes of the "
            "same account use and prune the same directory"
        ),
    }


class Heartbeat:
    """The longest gap between two ticks of a thread of this process.

    A gap far above the interval says this process did not run for that long (stopped, frozen
    or starved). It says nothing about a child that was stopped while this process ran.
    """

    def __init__(self, interval_seconds: float = 1.0):
        self.interval_seconds = interval_seconds
        self.longest_gap_seconds = 0.0
        self.ticks = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def _beat(self) -> None:
        last = time.monotonic()
        while not self._stop.wait(self.interval_seconds):
            now = time.monotonic()
            self.longest_gap_seconds = max(self.longest_gap_seconds, now - last)
            self.ticks += 1
            last = now

    def __enter__(self) -> Heartbeat:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def record(self) -> dict[str, object]:
        return {
            "interval_seconds": self.interval_seconds,
            "ticks": self.ticks,
            "longest_gap_seconds": round(self.longest_gap_seconds, 3),
        }


def _pytest(
    tree: Path,
    targets: tuple[str, ...],
    skip: tuple[str, ...] = (),
    timeout_seconds: int = PYTEST_TIMEOUT_S,
    evidence: dict | None = None,
) -> list[str]:
    """Node ids that fail or error in `tree`. Tests in `skip` are deselected.

    With `evidence`, everything the process was given and everything it wrote is put there, so
    that the list returned can be derived again from retained bytes and the run repeated.
    """
    present = tuple(t for t in targets if (tree / t).exists()) if targets else ()
    deselect = [arg for test in (*TESTS_NOT_RUN, *skip) for arg in ("--deselect", test)]
    argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *deselect, *present]
    env = {"PYTHONPATH": str(tree / "src"), "PATH": "/usr/bin:/bin", "HOME": str(tree)}
    if evidence is not None:
        evidence.update(
            {
                "argv": argv,
                "env": env,
                "cwd": str(tree),
                "timeout_seconds": timeout_seconds,
                "machine_before": machine_observation(),
                "started_at": _utc_now(),
            }
        )
        clocks_before = _clocks()
        children_before = resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
    try:
        with Heartbeat() as heartbeat:
            proc = subprocess.run(
                argv,
                cwd=tree,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=env,
            )
    except subprocess.TimeoutExpired:
        # Not a verdict: a hang and a loaded machine look the same from here.
        raise PytestTimeout(tree, timeout_seconds) from None
    failed = failed_nodes(proc.stdout, proc.stderr, proc.returncode)
    if evidence is not None:
        clocks_after = _clocks()
        elapsed = {
            name: (
                None
                if clocks_before[name] is None or clocks_after[name] is None
                else round(clocks_after[name] - clocks_before[name], 3)
            )
            for name in clocks_before
        }
        child_cpu = None
        if children_before is not None:
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            child_cpu = round(
                (after.ru_utime + after.ru_stime)
                - (children_before.ru_utime + children_before.ru_stime),
                3,
            )
        evidence.update(
            {
                "ended_at": _utc_now(),
                "returncode": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "elapsed_seconds": elapsed,
                "children_cpu_seconds": child_cpu,
                "children_cpu_seconds_note": (
                    "children of this process that ended in the interval; with more than one "
                    "pytest process at a time it is not of this process alone"
                ),
                "heartbeat": heartbeat.record(),
                "machine_after": machine_observation(),
                "failed": failed,
            }
        )
    return failed


def _prepare(
    tree: Path,
    mutant: tuple[str, str, str, str, str, str] | None,
    without: tuple[str, ...] = (),
) -> None:
    """Copy the tracked files to `tree`, plant `mutant` (or the control), leave out `without`."""
    _copy_tree(tree)
    if mutant is None:
        for rel in MUTATED_FILES:
            path = tree / rel
            path.write_text(path.read_text(encoding="utf-8") + COMMENT, encoding="utf-8")
    else:
        _mid, rel, _kind, _what, anchor, repl = mutant
        path = tree / rel
        path.write_text(path.read_text(encoding="utf-8").replace(anchor, repl), "utf-8")
    for rel in without:
        (tree / rel).unlink(missing_ok=True)


def retain_pytest_output(stem: Path, sink: dict) -> dict:
    """Write the output a control wrote beside the journal mirror; return the record without it."""
    kept = {key: value for key, value in sink.items() if key not in ("stdout", "stderr")}
    stem.parent.mkdir(parents=True, exist_ok=True)
    for stream in ("stdout", "stderr"):
        data = sink[stream].encode("utf-8")
        path = stem.with_name(f"{stem.name}.{stream}.txt")
        tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        kept[f"{stream}_file"] = path.name
        kept[f"{stream}_sha256"] = hashlib.sha256(data).hexdigest()
    return kept


def control_evidence_block(
    run_id: str,
    tree_key: str,
    control: list[str],
    replicate: list[str],
    phase_evidence: dict[str, object],
    process_starts: list[dict],
    journal_bytes: bytes,
) -> dict:
    """What the report says of its control. Nothing here judges the control; it is kept."""
    bundle = f"{CONTROL_EVIDENCE_DIR}/{run_id}"
    phases = {}
    for phase in CONTROL_PHASES:
        kept = phase_evidence.get(phase)
        if isinstance(kept, dict):
            phases[phase] = {"retained": True, **kept}
        else:
            phases[phase] = {
                "retained": False,
                "why": (
                    "the journal row was written by a run that kept no output of this pytest "
                    "process; the list cannot be derived again from retained bytes"
                ),
            }
    return {
        "schema": CONTROL_EVIDENCE_SCHEMA,
        "run_id": run_id,
        "tree_key": tree_key,
        "bundle_dir": bundle,
        "journal": {
            "file": f"{bundle}/journal.jsonl",
            "sha256": hashlib.sha256(journal_bytes).hexdigest(),
            "state_when_copied": ROWS_COMPLETE_STATE,
        },
        "environment": measurement_environment(),
        "process_starts": process_starts,
        "resumed": len(process_starts) > 1,
        "phases": phases,
        "replication": {
            "what": (
                "the control was run a second time after the last mutant, on a new copy of the "
                "same tree; the two lists are compared as sets"
            ),
            "equal": sorted(set(control)) == sorted(set(replicate)),
            "only_in_control": sorted(set(control) - set(replicate)),
            "only_in_replicate": sorted(set(replicate) - set(control)),
        },
    }


def export_control_evidence(
    block: dict, journal_bytes: bytes, mirror_dir: Path, root: Path | None = None
) -> Path:
    """Copy the journal and the retained control output into the tree, to be committed."""
    bundle = (ROOT if root is None else root) / block["bundle_dir"]
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "journal.jsonl").write_bytes(journal_bytes)
    for phase in CONTROL_PHASES:
        kept = block["phases"][phase]
        if not kept["retained"]:
            continue
        for stream in ("stdout", "stderr"):
            shutil.copyfile(mirror_dir / kept[f"{stream}_file"], bundle / kept[f"{stream}_file"])
    (bundle / "evidence.json").write_text(
        json.dumps(block, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return bundle


def _run(
    mutant: tuple[str, str, str, str, str, str] | None,
    targets: tuple[str, ...],
    skip: tuple[str, ...] = (),
    without: tuple[str, ...] = (),
    timeout_seconds: int = PYTEST_TIMEOUT_S,
    evidence: dict | None = None,
) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="statute-mutant-") as tmp:
        tree = Path(tmp)
        _prepare(tree, mutant, without)
        if evidence is None:
            return _pytest(tree, targets, skip, timeout_seconds)
        return _pytest(tree, targets, skip, timeout_seconds, evidence)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mutated_file_sha256(root: Path = ROOT) -> dict[str, str]:
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in MUTATED_FILES}


def never_run_files(report: dict, root: Path = ROOT) -> list[str]:
    """Hashed files whose change cannot move a row: left out as a whole by the run and by this script.

    The report must say so itself (`tests_not_run`), the script must still leave the file out,
    and the file, if it is there, must parse: a file pytest cannot collect stops every run.
    """
    out = []
    for rel in NEVER_RUN_FILES:
        if rel not in report.get("tests_not_run", {}):
            continue
        path = root / rel
        if path.exists():
            try:
                compile(path.read_bytes(), rel, "exec", dont_inherit=True)
            except (SyntaxError, ValueError):
                continue
        out.append(rel)
    return out


def report_differences(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """(why the report is stale, hashed files that differ and cannot move a row)."""
    path = root / REPORT.relative_to(ROOT)
    if not path.exists():
        return ["no report file"], []
    report = json.loads(path.read_text(encoding="utf-8"))
    why = []
    if report.get("mutants_sha256") != mutants_sha256():
        why.append("the mutant list changed")
    recorded = report.get("mutated_file_sha256", {})
    why += [f"{rel} changed" for rel, sha in mutated_file_sha256(root).items() if recorded.get(rel) != sha]
    suite = report.get("suite_file_sha256")
    if not suite:
        # Hashes of six files say nothing about which tests existed when the rows were made.
        why.append("the report records no hash of the source and test files it was run on")
        return why, []
    now = suite_file_sha256(root)
    mutated = set(MUTATED_FILES)
    differ = [(rel, "changed") for rel in sorted(set(suite) & set(now) - mutated) if suite[rel] != now[rel]]
    differ += [(rel, "was added") for rel in sorted(set(now) - set(suite))]
    differ += [(rel, "was removed") for rel in sorted(set(suite) - set(now))]
    exempt = set(never_run_files(report, root))
    why += [f"{rel} {how}" for rel, how in differ if rel not in exempt]
    return why, [f"{rel} {how}" for rel, how in differ if rel in exempt]


def report_staleness(root: Path = ROOT) -> list[str]:
    """Why the committed report is not evidence about this tree; empty when it is."""
    return report_differences(root)[0]


def origin_problems(root: Path = ROOT) -> list[str]:
    """Why the origin file, if there is one, does not describe the committed report."""
    path = root / ORIGIN.relative_to(ROOT)
    if not path.exists():
        return []
    report = root / REPORT.relative_to(ROOT)
    origin = json.loads(path.read_text(encoding="utf-8"))
    if not report.exists() or origin.get("report_sha256") != _sha256(report):
        return ["it names another report: the report was replaced, delete the file or write the new origin"]
    return []


def freshness(root: Path = ROOT) -> dict:
    """What the committed report is a report of, set against the tree as it is. No test run."""
    path = root / REPORT.relative_to(ROOT)
    stale, never_run = report_differences(root)
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    origin_path = root / ORIGIN.relative_to(ROOT)
    origin = None
    if origin_path.exists():
        read = json.loads(origin_path.read_text(encoding="utf-8"))
        origin = {
            "file": str(ORIGIN.relative_to(ROOT)),
            "names_this_report": not origin_problems(root),
            "written_by": read.get("written_by"),
            "copied_byte_for_byte": read.get("copied_byte_for_byte"),
        }
    if stale:
        state = "behind"
    elif never_run:
        state = "current_but_for_files_never_run_on_a_mutant"
    else:
        state = "current"
    return {
        "what": (
            "which tree data/manifests/statute_mutants_report.json is a report of, and how the "
            "hashed files of the tree this file is committed with differ from it"
        ),
        "written_by": "scripts/statute_mutants.py --freshness; no mutant planted, no test run",
        "holds_for": (
            "the tree this file is committed with. scripts/statute_mutants.py --check exits 1 "
            "when it is not what the tree gives; make validate does not run that check"
        ),
        "report_sha256": _sha256(path) if path.exists() else None,
        "run_on": report.get("run_on"),
        "pytest_processes_at_a_time": report.get("pytest_processes_at_a_time"),
        "survivors": report.get("survivors"),
        "killed_only_by_regeneration_gate": report.get("killed_only_by_regeneration_gate"),
        "state": state,
        "differ_and_make_the_report_stale": stale,
        "differ_and_are_never_run_on_a_mutant": never_run,
        "never_run_on_a_mutant": {rel: NEVER_RUN_WHY for rel in never_run_files(report, root)},
        "not_compared": NOT_COMPARED,
        "report_origin": origin,
    }


def freshness_problems(root: Path = ROOT) -> list[str]:
    """Why the committed freshness file is not what this tree gives."""
    path = root / FRESHNESS.relative_to(ROOT)
    if not path.exists():
        return ["no freshness file: run with --freshness"]
    if json.loads(path.read_text(encoding="utf-8")) != freshness(root):
        return ["it is not what this tree gives: run with --freshness"]
    return []


def _summary(rows: list[dict]) -> dict:
    survivors = [r["id"] for r in rows if not r["killed_by_behaviour_test"]]
    only_regeneration = [
        r["id"]
        for r in rows
        if r["killed_by_behaviour_test"]
        and all(t in REGENERATION_GATES for t in r["behaviour_tests_failing"])
    ]
    by_kind: dict[str, dict[str, int]] = {}
    for r in rows:
        cell = by_kind.setdefault(
            r["kind"], {"mutants": 0, "survived": 0, "killed_only_by_regeneration_gate": 0}
        )
        cell["mutants"] += 1
        cell["survived"] += r["id"] in survivors
        cell["killed_only_by_regeneration_gate"] += r["id"] in only_regeneration
    return {
        "n_mutants": len(rows),
        "n_killed_by_behaviour_test": len(rows) - len(survivors),
        "n_survived": len(survivors),
        "survivors": survivors,
        "regeneration_gates": list(REGENERATION_GATES),
        "n_killed_only_by_regeneration_gate": len(only_regeneration),
        "killed_only_by_regeneration_gate": only_regeneration,
        "by_kind": dict(sorted(by_kind.items())),
    }


def _write(report: dict) -> None:
    rows = report.pop("rows")
    recheck = report.pop("recheck_of_survivors", None)
    for key in list(_summary(rows)):
        report.pop(key, None)
    report.update(_summary(rows))
    if recheck is not None:
        report["recheck_of_survivors"] = recheck
    report["rows"] = rows
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _recheck() -> int:
    stale = report_staleness()
    if stale:
        print(f"cannot recheck a stale report: {'; '.join(stale)}", file=sys.stderr)
        return 1
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    control = _run(None, ENGINE_TESTS)
    print(f"control: {len(control)} engine tests fail without a behaviour change", flush=True)
    by_id = {m[0]: m for m in MUTANTS}
    failing = {}
    for mid in report["survivors"]:
        failing[mid] = [t for t in _run(by_id[mid], ENGINE_TESTS) if t not in control]
        print(mid, "killed" if failing[mid] else "SURVIVED", flush=True)
    report["recheck_of_survivors"] = {
        "what": "survivors of the run planted again after tests were added; engine test files only",
        "test_file_sha256": {
            rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            for rel in ENGINE_TESTS
            if (ROOT / rel).exists()
        },
        "control_failures_not_counted_as_kills": control,
        "behaviour_tests_failing": failing,
        "still_surviving": [mid for mid, tests in failing.items() if not tests],
    }
    _write(report)
    print(f"still surviving: {report['recheck_of_survivors']['still_surviving']}")
    return 0


def regeneration_only_staleness(root: Path = ROOT) -> list[str]:
    """Why the committed regeneration-only recheck is not evidence about this tree."""
    path = root / REGENERATION_ONLY.relative_to(ROOT)
    report = root / REPORT.relative_to(ROOT)
    listed = None
    if report.exists():
        listed = json.loads(report.read_text(encoding="utf-8")).get("killed_only_by_regeneration_gate")
    if not path.exists():
        # A report that lists no such mutant leaves nothing to recheck.
        return [] if listed == [] else ["no recheck file"]
    if listed == []:
        return ["the report lists no regeneration-only mutant: the file is of an earlier report, delete it"]
    try:
        recheck = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ["the recheck file is not JSON"]
    if not isinstance(recheck, dict):
        return ["the recheck file is not a JSON object"]
    why = []
    if recheck.get("schema_version") != REGENERATION_ONLY_SCHEMA:
        why.append(
            f"schema version {recheck.get('schema_version', 1)}, "
            f"this script writes {REGENERATION_ONLY_SCHEMA}"
        )
    if recheck.get("mutants_sha256") != mutants_sha256():
        why.append("the mutant list changed")
    if not report.exists() or recheck.get("report_sha256") != _sha256(report):
        why.append("the report it rechecks was replaced")
    recorded = {**recheck.get("mutated_file_sha256", {}), **recheck.get("test_file_sha256", {})}
    for rel, sha in recorded.items():
        now = root / rel
        if not now.exists() or _sha256(now) != sha:
            why.append(f"{rel} changed")
    return why


def _code_refers_to_recheck(source: str) -> bool:
    """Whether Python `source` refers to the recheck file in code. Docstrings are not code."""
    tree = ast.parse(source)
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            if id(node) in docstrings:
                continue
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if RECHECK_FILE_STEM in text:
                return True
        elif isinstance(node, ast.Name) and node.id in RECHECK_NAMES:
            return True
        elif isinstance(node, ast.Attribute) and node.attr in RECHECK_NAMES:
            return True
        elif isinstance(node, ast.alias) and node.name.split(".")[-1] in RECHECK_NAMES:
            return True
    return False


def recheck_readers(root: Path = ROOT, files: tuple[str, ...] | None = None) -> list[str]:
    """Files among `files` whose code refers to the recheck file.

    A test that reads the file `--regeneration-only` writes says something about the file as it
    was before the run, so it is not run there. This is how the mode knows none is. `files`
    defaults to the files the mode runs and the `conftest.py` files pytest would load with them.
    A file that does not parse is listed: what it reads cannot be told.
    """
    if files is None:
        files = (*ENGINE_TESTS, "conftest.py", "tests/conftest.py")
    found = []
    for rel in files:
        path = root / rel
        if not path.exists():
            continue
        try:
            if _code_refers_to_recheck(path.read_text(encoding="utf-8")):
                found.append(rel)
        except SyntaxError:
            found.append(rel)
    return found


def regeneration_only_refusal(root: Path = ROOT) -> list[str]:
    """Why `--regeneration-only` must not start a pytest run on this tree; empty when it may."""
    why = [
        f"{rel} checks the recheck file and is among the files the recheck runs"
        for rel in RECHECK_CHECK_FILES
        if rel in ENGINE_TESTS
    ]
    readers = [rel for rel in recheck_readers(root) if rel not in RECHECK_CHECK_FILES]
    if readers:
        why.append(
            f"test files the recheck runs refer to the file it writes: {readers}; "
            f"move those tests to {RECHECK_CHECK_FILES[1]}"
        )
    return why


def _outcome_problem(test: str, files_run: tuple[str, ...], not_run: tuple[str, ...]) -> str:
    """Why a recorded pytest outcome cannot come from a run of the recheck; empty when it can."""
    rel, sep, name = test.partition("::")
    if not sep or not name or not rel.endswith(".py") or " " in rel:
        return f"{test[:80]!r} is not a test: a pytest process did not end as a test run"
    if rel in RECHECK_CHECK_FILES:
        return f"{test} checks the recheck file and is never run by the recheck"
    if test in not_run or rel in not_run:
        return f"{test} is deselected in every run of the recheck"
    if rel not in files_run:
        return f"{test} is in a file the recheck does not run"
    return ""


def regeneration_only_manifest(
    report_bytes: bytes,
    control: list[str],
    failed_by_id: dict[str, list[str]],
    root: Path = ROOT,
) -> dict:
    """What `--regeneration-only` writes, from the report and the pytest outcomes alone.

    Nothing here reads the recheck file. An outcome the mode cannot have produced is refused:
    a test of a file that checks the recheck file, a test the mode deselects, a test of a file
    it does not run, or a line that is not a test (pytest ended some other way).
    """
    report = json.loads(report_bytes.decode("utf-8"))
    if report.get("mutants_sha256") != mutants_sha256():
        raise ValueError("the mutant list changed since the report; its ids name other mutants")
    ids = report["killed_only_by_regeneration_gate"]
    if not ids:
        raise ValueError("the report lists no regeneration-only mutant; no file is written")
    if list(failed_by_id) != ids:
        raise ValueError(f"outcomes are for {list(failed_by_id)}, the report lists {ids}")
    files_run = tuple(rel for rel in ENGINE_TESTS if (root / rel).exists())
    not_run = (*TESTS_NOT_RUN, *REGENERATION_GATES)
    for test in [*control, *(t for tests in failed_by_id.values() for t in tests)]:
        problem = _outcome_problem(test, files_run, not_run)
        if problem:
            raise ValueError(problem)
    by_id = {m[0]: m for m in MUTANTS}
    rows = []
    for mid, failed in failed_by_id.items():
        _mid, rel, kind, what, _anchor, _repl = by_id[mid]
        behaviour = [t for t in failed if t not in control]
        rows.append(
            {
                "id": mid,
                "file": rel,
                "kind": kind,
                "mutant": what,
                "killed_by_a_test_that_states_a_rule": bool(behaviour),
                "tests_failing": behaviour,
                "byte_gates_failing": [t for t in failed if t in control],
            }
        )
    return {
        "schema_version": REGENERATION_ONLY_SCHEMA,
        "what": (
            "the mutants the report lists under killed_only_by_regeneration_gate, planted again "
            "one at a time; engine test files only, regeneration gates deselected"
        ),
        "not_a_new_run": (
            "the other mutants are not planted and the files outside test_files are not run; "
            "data/manifests/statute_mutants_report.json is unchanged and its staleness is its own"
        ),
        "independent_of_this_file": (
            "the copy of the tree each pytest run is made in does not hold this file, no test "
            "file run refers to it, and the tests that check it are in check_files_not_run"
        ),
        "check_files_not_run": list(RECHECK_CHECK_FILES),
        "files_left_out_of_every_copy": [RECHECK_REL],
        "report_sha256": hashlib.sha256(report_bytes).hexdigest(),
        "mutants_the_report_lists": ids,
        "mutants_sha256": mutants_sha256(),
        "mutated_file_sha256": mutated_file_sha256(root),
        "test_file_sha256": {
            rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in files_run
        },
        "tests_not_run": {
            **TESTS_NOT_RUN_WHY,
            **dict.fromkeys(REGENERATION_GATES, "regeneration gate: states no rule"),
        },
        "splits_generated_by_the_tests_run": ["dev", "val_cal"],
        "python": platform.python_version(),
        "control_failures_not_counted_as_kills": control,
        "n_mutants": len(rows),
        "n_killed_by_a_test_that_states_a_rule": sum(
            r["killed_by_a_test_that_states_a_rule"] for r in rows
        ),
        "still_only_regeneration_gate": [
            r["id"] for r in rows if not r["killed_by_a_test_that_states_a_rule"]
        ],
        "rows": rows,
    }


def _test_names(root: Path, rel: str) -> set[str]:
    path = root / rel
    if not path.exists():
        return set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def regeneration_only_problems(recheck: object, report: dict, root: Path = ROOT) -> list[str]:
    """Why `recheck` is not a file this script wrote for `report`; empty when it is.

    Hashes of files and of the report's bytes are not compared here: `regeneration_only_staleness`
    reports those. `recheck` is None when there is no file.
    """
    listed = report.get("killed_only_by_regeneration_gate")
    if not listed:
        # A full run supersedes the recheck (D074's reversal clause, D089).
        if recheck is not None:
            return ["delete the recheck file: the report lists no mutant for it"]
        return []
    if recheck is None:
        return ["no recheck file, and the report lists mutants for one"]
    if not isinstance(recheck, dict):
        return ["the recheck file is not a JSON object"]
    why = []
    if recheck.get("schema_version") != REGENERATION_ONLY_SCHEMA:
        why.append(f"schema version {recheck.get('schema_version', 1)}")
    if recheck.get("mutants_sha256") != mutants_sha256():
        why.append("made from another mutant list")
    rows = recheck.get("rows", [])
    if [r.get("id") for r in rows] != listed or recheck.get("mutants_the_report_lists") != listed:
        why.append("rows are not the report's regeneration-only mutants, in its order")
    not_run = set(recheck.get("tests_not_run", {}))
    if not {*REGENERATION_GATES, *TESTS_NOT_RUN} <= not_run:
        why.append("a regeneration gate or a never-run test is missing from tests_not_run")
    if recheck.get("splits_generated_by_the_tests_run") != ["dev", "val_cal"]:
        why.append("splits generated are not dev and val_cal")
    if recheck.get("check_files_not_run") != list(RECHECK_CHECK_FILES):
        why.append("does not name the files that check it")
    if recheck.get("files_left_out_of_every_copy") != [RECHECK_REL]:
        why.append("does not say it was left out of the copies")
    files_run = set(recheck.get("test_file_sha256", {}))
    if files_run & set(RECHECK_CHECK_FILES):
        why.append("a file that checks it was among the files run")
    if RULE_TEST_FILE not in files_run:
        why.append(f"{RULE_TEST_FILE} was not among the files run")
    control = recheck.get("control_failures_not_counted_as_kills", [])
    still = [r.get("id") for r in rows if not r.get("tests_failing")]
    if recheck.get("still_only_regeneration_gate") != still:
        why.append("still_only_regeneration_gate is not the rows without a failing test")
    if still:
        why.append(f"no test states the rule of {still}")
    if recheck.get("n_mutants") != len(rows):
        why.append("n_mutants is not the number of rows")
    if recheck.get("n_killed_by_a_test_that_states_a_rule") != len(rows) - len(still):
        why.append("n_killed_by_a_test_that_states_a_rule is not what the rows say")
    recorded = set(control)
    for row in rows:
        failing, gates = row.get("tests_failing", []), row.get("byte_gates_failing", [])
        recorded |= {*failing, *gates}
        if row.get("killed_by_a_test_that_states_a_rule") != bool(failing):
            why.append(f"{row.get('id')}: the verdict is not what its tests say")
        if set(failing) & not_run:
            why.append(f"{row.get('id')}: a test that was not run is listed as failing")
        if set(failing) & set(control):
            why.append(f"{row.get('id')}: a control failure is counted as a kill")
        if not set(gates) <= set(control):
            why.append(f"{row.get('id')}: a byte gate that is not a control failure")
        if failing and not any(t.startswith(RULE_TEST_FILE + "::") for t in failing):
            why.append(f"{row.get('id')} fails no test of {RULE_TEST_FILE}")
    for test in sorted(recorded):
        rel, _, name = test.partition("::")
        problem = _outcome_problem(test, tuple(files_run), (*TESTS_NOT_RUN, *REGENERATION_GATES))
        if problem:
            why.append(problem)
        # A renamed or deleted test must not stay in the file as evidence.
        elif name.split("[", 1)[0] not in _test_names(root, rel):
            why.append(f"{test} is not a test of this tree")
    return why


def regeneration_only_progress(control: list[str], failed: list[str], root: Path = ROOT) -> str:
    """The line `--regeneration-only` prints for one mutant while it runs.

    An outcome the mode cannot have produced is not a kill here either: the file is refused at
    the end of the run (`regeneration_only_manifest`), and the line printed before that does
    not say `killed` for a pytest process that did not end as a test run.
    """
    files_run = tuple(rel for rel in ENGINE_TESTS if (root / rel).exists())
    not_run = (*TESTS_NOT_RUN, *REGENERATION_GATES)
    for test in [*control, *failed]:
        problem = _outcome_problem(test, files_run, not_run)
        if problem:
            return "NOT DECIDED: " + problem
    if any(t not in control for t in failed):
        return "killed"
    return "STILL ONLY A REGENERATION GATE"


def _regeneration_only(report_path: Path | None = None, out_path: Path | None = None) -> int:
    """Plant the report's regeneration-only mutants; record the tests that state a rule."""
    report_path = REPORT if report_path is None else report_path
    out_path = REGENERATION_ONLY if out_path is None else out_path
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes.decode("utf-8"))
    if report.get("mutants_sha256") != mutants_sha256():
        print("the mutant list changed since the report; its ids name other mutants", file=sys.stderr)
        return 1
    listed = report["killed_only_by_regeneration_gate"]
    if not listed:
        # Nothing to plant and nothing a control could be compared with: no pytest process, and
        # no file. A recheck file left in the tree is of an earlier report (D074, D089).
        print("the report lists no regeneration-only mutant; nothing planted, nothing written")
        return 0
    refusal = regeneration_only_refusal()
    if refusal:
        print("; ".join(refusal), file=sys.stderr)
        return 1
    by_id = {m[0]: m for m in MUTANTS}
    without = (RECHECK_REL,)
    control = _run(None, ENGINE_TESTS, REGENERATION_GATES, without)
    print(f"control: {len(control)} engine tests fail without a behaviour change", flush=True)
    failed_by_id: dict[str, list[str]] = {}
    for mid in listed:
        failed_by_id[mid] = _run(by_id[mid], ENGINE_TESTS, REGENERATION_GATES, without)
        print(mid, regeneration_only_progress(control, failed_by_id[mid]), flush=True)
    try:
        out = regeneration_only_manifest(report_bytes, control, failed_by_id)
    except ValueError as exc:
        # Not a verdict: the file as it was is left alone, and --check keeps calling it stale.
        print(f"no recheck file written: {exc}", file=sys.stderr)
        return 1
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"still only a regeneration gate: {out['still_only_regeneration_gate']}")
    return 0


def _tree_key() -> str:
    """Hash of everything a mutant run reads: the tracked files, this script and its test."""
    digest = hashlib.sha256()
    for rel in sorted({*_tracked_files(), "scripts/statute_mutants.py", "tests/test_statute_mutants.py"}):
        path = ROOT / rel
        if rel == str(REPORT.relative_to(ROOT)) or not path.is_file():
            continue
        digest.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    digest.update(json.dumps([MUTANTS, TESTS_NOT_RUN, ENGINE_TESTS, platform.python_version()]).encode())
    return digest.hexdigest()


def _utc_now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def measurement_journal_rows(done: dict[str, object]) -> dict[str, object]:
    """Control and mutant rows of a journal; lifecycle entries are not measurement rows."""
    return {key: value for key, value in done.items() if not key.startswith("_")}


def _mirror_root() -> Path:
    configured = os.environ.get(MIRROR_ENV)
    if configured:
        return Path(configured)
    return Path.home() / "contabench-durable" / "statute-mutant-journals"


def _mirror_key_dir(tree_key: str) -> Path:
    return _mirror_root() / tree_key[:16]


def _write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _mirror_write(journal: Path, mirror_file: Path, tree_key: str, run_id: str) -> None:
    """Atomically mirror every journal byte written so far outside the tree and outside /tmp."""
    mirror_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = mirror_file.with_name(f"{mirror_file.name}.tmp-{os.getpid()}")
    tmp.write_bytes(journal.read_bytes())
    os.replace(tmp, mirror_file)
    _write_json_atomic(
        mirror_file.parent / "latest.json",
        {
            "schema": "contabench.statute_mutant_journal_mirror_index.v1",
            "tree_key": tree_key,
            "tree_key16": tree_key[:16],
            "run_id": run_id,
            "journal_file": mirror_file.name,
            "mirrored_at": _utc_now(),
        },
    )


def _journal_add(
    path: Path,
    key: str,
    value: object,
    mirror_file: Path | None = None,
    tree_key: str = "",
    run_id: str = "",
) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
        handle.flush()
    if mirror_file is not None:
        _mirror_write(path, mirror_file, tree_key, run_id)


def _restore_journal_from_mirror(journal: Path, tree_key: str) -> Path | None:
    """Restore the newest mirrored journal of exactly this content key, or None.

    The mirror is operational insurance, never evidence by itself. The content key is in its
    directory name and is checked again in the journal metadata when metadata exists.
    """
    key_dir = _mirror_key_dir(tree_key)
    latest_path = key_dir / "latest.json"
    try:
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if latest.get("tree_key") != tree_key or latest.get("tree_key16") != tree_key[:16]:
        return None
    name = latest.get("journal_file")
    if not isinstance(name, str) or Path(name).name != name:
        return None
    source = key_dir / name
    if not source.is_file():
        return None
    entries = _journal_read(source)
    meta = entries.get(RUN_META_KEY)
    if not isinstance(meta, dict) or meta.get("tree_key") != tree_key:
        return None
    journal.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, journal)
    return source


def _preserve_journal(path: Path) -> Path | None:
    """Move an old journal aside without deleting or overwriting a byte of it."""
    if not path.exists():
        return None
    stamp = _utc_now().replace("-", "").replace(":", "").replace("Z", "Z")
    target = path.with_name(f"{path.name}.preserved-{stamp}-{os.getpid()}")
    path.rename(target)
    return target


def _pid_is_live_runner(pid: object) -> bool:
    """Conservative local liveness check for the process a lock names."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        # Without procfs, a live pid is treated as live: refusing is safer than corrupting a journal.
        return True
    return b"statute_mutants.py" in cmdline


def _live_lock(lock_path: Path) -> dict[str, object] | None:
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if _pid_is_live_runner(lock.get("pid")):
        return lock
    return None



def _acquire_lock(lock_path: Path, token: dict[str, object]) -> dict[str, object] | None:
    """Atomically create the live lock, or return the live lock that refuses this run.

    A stale or unreadable lock file is removed only after the liveness check has refused it.
    Creation uses O_EXCL: two runners that race cannot both treat the same replace-write as
    their own acquisition.
    """
    body = (json.dumps(token, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(100):
        try:
            fd = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            live = _live_lock(lock_path)
            if live is not None:
                return live
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                return {"error": f"could not clear stale statute-mutant lock {lock_path}"}
            continue
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
            handle.flush()
        return None
    return {"error": f"could not acquire statute-mutant lock {lock_path}"}

def _journal_read(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    out: dict[str, object] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:  # a line cut short when the run was stopped
            continue
        out[entry["key"]] = entry["value"]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="anchors and report staleness only")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--only", default="", help="comma-separated ids; engine tests only")
    parser.add_argument("--fresh", action="store_true", help="preserve the journal of a stopped run and start a new measurement")
    parser.add_argument(
        "--require-journal",
        action="store_true",
        help="refuse to start when no same-content journal or mirror exists; for controlled resumes",
    )
    parser.add_argument("--recheck", action="store_true", help="replant the report's survivors")
    parser.add_argument(
        "--regeneration-only",
        action="store_true",
        help="replant the report's regeneration-only mutants; writes its own file",
    )
    parser.add_argument(
        "--summarise", action="store_true", help="rewrite the report's summary from its rows"
    )
    parser.add_argument(
        "--freshness", action="store_true", help="write the freshness file; no test run"
    )
    parser.add_argument(
        "--pytest-timeout-seconds",
        type=int,
        default=PYTEST_TIMEOUT_S,
        help="resource bound for one pytest process; hitting it is interruption, never a verdict",
    )
    parser.add_argument(
        "--require-validation-receipt",
        action="store_true",
        help="before a full measurement, require a green exact make-validate receipt of HEAD",
    )
    parser.add_argument(
        "--require-heavy-authorization",
        action="store_true",
        help=f"before a full measurement, require {HEAVY_ENV} to name HEAD exactly",
    )
    args = parser.parse_args()

    if args.pytest_timeout_seconds < 1:
        print("--pytest-timeout-seconds must be positive", file=sys.stderr)
        return 2
    if args.fresh and args.require_journal:
        print("--fresh and --require-journal name opposite measurement paths", file=sys.stderr)
        return 2

    bad = anchors_apply()
    if bad:
        print(f"anchors do not apply: {bad}", file=sys.stderr)
        return 1
    if args.check:
        print(f"{len(MUTANTS)} mutants, every anchor occurs exactly once")
        stale, never_run = report_differences()
        stale_recheck = regeneration_only_staleness()
        current = (
            "is of the current mutant list and of every tracked file under "
            + " and ".join(SUITE_DIRS)
            + (" as it is now" if not never_run else " that a mutant run executes")
            + f". Not compared: {NOT_COMPARED}"
        )
        current_recheck = "is of the committed report, the current mutant list and the files it hashed"
        for path, why, ok in (
            (REPORT, stale, current),
            (REGENERATION_ONLY, stale_recheck, current_recheck),
        ):
            if not path.exists() and not why:
                print(f"{path.relative_to(ROOT)}: absent, and the report lists no mutant to recheck")
            elif why:
                shown = "; ".join(why[:12]) + (f"; and {len(why) - 12} more" if len(why) > 12 else "")
                print(f"{path.relative_to(ROOT)} is stale: {shown}", file=sys.stderr)
            else:
                print(f"{path.relative_to(ROOT)} {ok}")
        if never_run:
            print(
                "differs from the run and is not counted as stale, because no test of it is "
                f"run on a mutant: {'; '.join(never_run)}"
            )
        not_fresh = freshness_problems()
        bad_origin = origin_problems()
        for path, why, ok in (
            (FRESHNESS, not_fresh, "is what this tree gives"),
            (ORIGIN, bad_origin, "names the committed report by its hash"),
        ):
            if why:
                print(f"{path.relative_to(ROOT)}: {'; '.join(why)}", file=sys.stderr)
            elif path.exists():
                print(f"{path.relative_to(ROOT)} {ok}")
        return 1 if stale or stale_recheck or not_fresh or bad_origin else 0

    if args.freshness:
        FRESHNESS.write_text(
            json.dumps(freshness(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"{FRESHNESS.relative_to(ROOT)}: {freshness()['state']}")
        return 0
    if args.summarise:
        _write(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    if args.recheck:
        return _recheck()
    if args.regeneration_only:
        return _regeneration_only()

    if args.only:
        # One mutant after another against the engine-facing files. No control run, so a
        # failure listed here can be a byte gate; read the node ids. Nothing is written.
        wanted = set(args.only.split(","))
        for mutant in MUTANTS:
            if mutant[0] in wanted:
                print(
                    mutant[0],
                    mutant[3],
                    json.dumps(
                        _run(
                            mutant,
                            ENGINE_TESTS,
                            timeout_seconds=args.pytest_timeout_seconds,
                        )
                    ),
                    flush=True,
                )
        return 0

    if args.require_validation_receipt or args.require_heavy_authorization:
        head = head_commit()
        validation_refusal = (
            validation_receipt_refusal(head) if args.require_validation_receipt else None
        )
        precondition_problems = execution_precondition_problems(
            head,
            os.environ.get(HEAVY_ENV),
            validation_refusal,
            require_validation=args.require_validation_receipt,
            require_heavy=args.require_heavy_authorization,
            tracked_lines=tracked_status_lines(),
        )
        if precondition_problems:
            for problem in precondition_problems:
                print(f"execution precondition refused: {problem}", file=sys.stderr)
            return 2

    started_on = _git_state()
    suite_at_start = suite_file_sha256()
    tree_key = _tree_key()
    key16 = tree_key[:16]
    journal = Path(tempfile.gettempdir()) / f"statute_mutants_{key16}.jsonl"
    key_dir = _mirror_key_dir(tree_key)
    lock_path = key_dir / "active-lock.json"

    live_lock = _live_lock(lock_path)
    if live_lock is not None:
        print(
            "a live statute_mutants.py process already holds this content-keyed journal; "
            f"refusing a parallel measurement: {live_lock}",
            file=sys.stderr,
        )
        return 2

    restored_from = None
    if not args.fresh and not journal.exists():
        restored_from = _restore_journal_from_mirror(journal, tree_key)
        if restored_from is not None:
            print(f"restored content-keyed journal mirror {restored_from} to {journal}", flush=True)

    preserved = None
    if args.fresh:
        preserved = _preserve_journal(journal)
        if preserved is not None:
            print(f"preserved prior journal as {preserved}; starting a new measurement", flush=True)

    done = _journal_read(journal) if journal.exists() else {}
    if args.require_journal and not done:
        print(
            f"no usable same-content journal or mirror exists at {journal}; refusing to call a new measurement a resume",
            file=sys.stderr,
        )
        return 2

    rows_done = measurement_journal_rows(done)
    prior_meta = done.get(RUN_META_KEY)
    if prior_meta is not None and not isinstance(prior_meta, dict):
        print(f"{journal}: malformed {RUN_META_KEY} entry", file=sys.stderr)
        return 2
    if isinstance(prior_meta, dict) and prior_meta.get("tree_key") not in (None, tree_key):
        print(f"{journal}: journal metadata names another content key", file=sys.stderr)
        return 2
    if rows_done:
        print(f"resuming from {journal}: {len(rows_done)} measurement entries", flush=True)

    if args.fresh or not isinstance(prior_meta, dict):
        if isinstance(prior_meta, dict):
            run_id = f"run-{_utc_now().replace('-', '').replace(':', '').replace('Z', 'Z')}-{os.getpid()}"
        elif rows_done:
            # A pre-lifecycle journal is still lawful same-content evidence. Adopt one stable
            # continuation identity rather than inventing facts about its original process.
            run_id = f"legacy-content-key-{key16}"
        else:
            run_id = f"run-{_utc_now().replace('-', '').replace(':', '').replace('Z', 'Z')}-{os.getpid()}"
    else:
        run_id = prior_meta.get("run_id")
    if not isinstance(run_id, str) or not run_id or Path(run_id).name != run_id:
        print(f"{journal}: malformed run_id in journal metadata", file=sys.stderr)
        return 2
    mirror_file = key_dir / f"{run_id}.jsonl"

    lock_token = {
        "schema": "contabench.statute_mutant_journal_lock.v1",
        "tree_key": tree_key,
        "tree_key16": key16,
        "run_id": run_id,
        "pid": os.getpid(),
        "started_at": _utc_now(),
    }
    key_dir.mkdir(parents=True, exist_ok=True)
    held_by = _acquire_lock(lock_path, lock_token)
    if held_by is not None:
        print(
            "a live statute_mutants.py process already holds this content-keyed journal; "
            f"refusing a parallel measurement: {held_by}",
            file=sys.stderr,
        )
        return 2
    journal_write_lock = threading.Lock()

    def add_journal(key: str, value: object) -> None:
        with journal_write_lock:
            _journal_add(journal, key, value, mirror_file, tree_key, run_id)

    meta_state = dict(prior_meta) if isinstance(prior_meta, dict) else {}
    meta_state.update(
        {
            "schema": JOURNAL_META_SCHEMA,
            "tree_key": tree_key,
            "tree_key16": key16,
            "run_id": run_id,
            "journal_path": str(journal),
            "mirror_path": str(mirror_file),
            "pytest_timeout_seconds": args.pytest_timeout_seconds,
            "pytest_processes_at_a_time": args.jobs,
            "python": platform.python_version(),
        }
    )
    process_starts = [
        dict(row) for row in meta_state.get("process_starts", []) if isinstance(row, dict)
    ]
    process_starts.append({"process_id": os.getpid(), "started_at": _utc_now()})
    meta_state["process_starts"] = process_starts
    if "measurement_started_at" not in meta_state:
        meta_state["measurement_started_at"] = None if rows_done else _utc_now()
        if rows_done:
            meta_state["measurement_started_at_unknown"] = "pre-lifecycle journal adopted"

    def write_meta(state: str, **updates: object) -> None:
        meta_state.update(
            {
                "measurement_state": state,
                "process_id": os.getpid(),
                "state_written_at": _utc_now(),
            }
        )
        meta_state.update(updates)
        add_journal(RUN_META_KEY, dict(meta_state))

    def pytest_attempt(phase: str, operation) -> list[str]:
        attempt = {
            "schema": JOURNAL_ATTEMPT_SCHEMA,
            "phase": phase,
            "state": "running",
            "process_id": os.getpid(),
            "started_at": _utc_now(),
            "timeout_seconds": args.pytest_timeout_seconds,
        }
        key = f"_attempt:{phase}"
        add_journal(key, attempt)
        try:
            result = operation()
        except PytestTimeout:
            attempt.update({"state": "timeout", "ended_at": _utc_now()})
            add_journal(key, attempt)
            raise
        attempt.update({"state": "completed", "ended_at": _utc_now()})
        add_journal(key, attempt)
        return result

    try:
        write_meta("in_progress", process_started_at=_utc_now())
        phase_evidence: dict[str, object] = {
            phase: done.get(EVIDENCE_PREFIX + phase) for phase in CONTROL_PHASES
        }

        def control_phase(phase: str) -> list[str]:
            """One control run, its output kept before its row is written; a journal row is reused."""
            if phase in rows_done:
                return list(rows_done[phase])
            sink: dict = {}
            failed = pytest_attempt(
                phase,
                lambda: _run(
                    None, (), timeout_seconds=args.pytest_timeout_seconds, evidence=sink
                ),
            )
            kept = retain_pytest_output(key_dir / f"{run_id}.{phase}", sink)
            phase_evidence[phase] = kept
            add_journal(EVIDENCE_PREFIX + phase, kept)
            add_journal(phase, failed)
            return failed

        try:
            byte_gates = control_phase(CONTROL_KEY)
            print(f"control: {len(byte_gates)} tests fail without a behaviour change", flush=True)

            def one(mutant: tuple[str, str, str, str, str, str]) -> dict:
                if mutant[0] in rows_done:
                    row = dict(rows_done[mutant[0]])
                    print(
                        row["id"],
                        "killed" if row["killed_by_behaviour_test"] else "SURVIVED",
                        "(journal)",
                        flush=True,
                    )
                    return row
                failed = pytest_attempt(
                    f"mutant:{mutant[0]}:engine_tests",
                    lambda: _run(
                        mutant, ENGINE_TESTS, timeout_seconds=args.pytest_timeout_seconds
                    ),
                )
                behaviour = [t for t in failed if t not in byte_gates]
                stage = "engine_tests"
                if all(t in REGENERATION_GATES for t in behaviour):
                    # Nothing failed, or only a regeneration gate did: the whole suite decides.
                    failed = pytest_attempt(
                        f"mutant:{mutant[0]}:full_suite",
                        lambda: _run(mutant, (), timeout_seconds=args.pytest_timeout_seconds),
                    )
                    behaviour = [t for t in failed if t not in byte_gates]
                    stage = "full_suite"
                row = {
                    "id": mutant[0],
                    "file": mutant[1],
                    "kind": mutant[2],
                    "mutant": mutant[3],
                    "killed_by_behaviour_test": bool(behaviour),
                    "decided_at": stage,
                    "behaviour_tests_failing": behaviour,
                    "byte_gates_failing": [t for t in failed if t in byte_gates],
                }
                add_journal(row["id"], row)
                print(row["id"], "killed" if behaviour else "SURVIVED", flush=True)
                return row

            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                rows = list(pool.map(one, MUTANTS))
            # The same tree, copied again and run again with nothing planted. A control list
            # that the same run cannot give twice is not a list to subtract from any row.
            replicate = control_phase(CONTROL_REPLICATE_KEY)
            print(
                f"control, second run: {len(replicate)} tests fail without a behaviour change",
                flush=True,
            )
        except PytestTimeout as exc:
            interruption = {
                "schema": "contabench.statute_mutant_interruption.v1",
                "kind": "pytest_timeout",
                "tree": str(exc.tree),
                "timeout_seconds": exc.timeout_seconds,
                "interrupted_at": _utc_now(),
                "is_a_mutant_verdict": False,
                "is_measurement_completion": False,
            }
            add_journal(LAST_INTERRUPTION_KEY, interruption)
            write_meta("interrupted_timeout", last_interruption=interruption)
            print(
                f"{exc}; interrupted measurement journal preserved at {journal} "
                f"with mirror {mirror_file}",
                file=sys.stderr,
            )
            return 1

        if suite_file_sha256() != suite_at_start or _git_state() != started_on:
            # The copies were made at different times from a tree that moved: not one run.
            write_meta("interrupted_tree_changed", interrupted_at=_utc_now())
            print("a tracked file changed during the run; no report written", file=sys.stderr)
            return 1

        write_meta(ROWS_COMPLETE_STATE)
        journal_bytes = journal.read_bytes()
        evidence_block = control_evidence_block(
            run_id, tree_key, byte_gates, replicate, phase_evidence, process_starts, journal_bytes
        )
        bundle = export_control_evidence(evidence_block, journal_bytes, key_dir)
        print(f"control evidence kept in {bundle.relative_to(ROOT)}; commit it with the report")
        if not evidence_block["replication"]["equal"]:
            # Negative evidence, kept: the bundle is in the tree. No report is written from it.
            write_meta(CONTROL_NOT_REPRODUCED_STATE, completed_at=_utc_now())
            differ = evidence_block["replication"]
            print(
                "the control did not give the same list twice "
                f"({len(differ['only_in_control'])} only in the first run, "
                f"{len(differ['only_in_replicate'])} only in the second); no report written",
                file=sys.stderr,
            )
            return 1

        report = {
            "what": "one statutory error planted at a time; which tests fail on behaviour",
            "mutants_sha256": mutants_sha256(),
            "mutated_file_sha256": mutated_file_sha256(),
            "suite_file_sha256": suite_at_start,
            "not_compared_by_check": NOT_COMPARED,
            "run_on": started_on,
            "splits_generated_by_the_tests_run": ["dev", "val_cal"],
            "tests_not_run": dict(TESTS_NOT_RUN_WHY),
            "python": platform.python_version(),
            "pytest_processes_at_a_time": args.jobs,
            "pytest_timeout_seconds_per_pytest_process": args.pytest_timeout_seconds,
            "measurement_journal_run_id": run_id,
            CONTROL_EVIDENCE_KEY: evidence_block,
            "control_failures_not_counted_as_kills": byte_gates,
            "full_suite_run_on": "every mutant that failed no engine test file on behaviour, or only a regeneration gate",
            "rows": rows,
        }
        _write(report)
        print(f"{report['n_mutants']} mutants, {report['n_survived']} survived: {report['survivors']}")
        if ORIGIN.exists():
            # The file describes a report that was copied in; this run wrote its own.
            ORIGIN.unlink()
            print(f"deleted {ORIGIN.relative_to(ROOT)}: it described the report this run replaced")
        FRESHNESS.write_text(json.dumps(freshness(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_meta("completed", completed_at=_utc_now())
        return 0
    finally:
        try:
            if lock_path.exists():
                current = json.loads(lock_path.read_text(encoding="utf-8"))
                if current.get("run_id") == run_id and current.get("pid") == os.getpid():
                    lock_path.unlink()
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    raise SystemExit(main())
