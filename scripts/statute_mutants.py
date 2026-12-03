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
tracked file changed; `--fresh` ignores the journal.

Two tests are never run on a mutant and so can never count as a kill: the anchor test, which
fails on every mutant by construction, and the Guard G-b test, which generates `test_frozen`
items. The report names both under `tests_not_run`. A mutant that only that G-b test would
catch is reported as a survivor.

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
`ENGINE_TESTS` are not run, and it does not make a stale report current.

What `--regeneration-only` writes does not depend on what the file held before. The copy of the
tree each of its pytest runs is made in does not hold the file, the mode refuses to start while a
test file it runs refers to the file (`recheck_readers`), and the tests that check the file are in
`RECHECK_CHECK_FILE`, which is outside `ENGINE_TESTS` and so is not run. Before schema version 2
the check was a test of an engine-facing file: it failed in the control whenever the file was
behind the report, and the file written then recorded that failure and was not what a second run
writes. `tests/test_regeneration_only_manifest.py` refuses a file of the older shape.

The report is evidence about the files whose hashes it records. `--check` exits 1 when those
files or the mutant list have changed since; `tests/test_statute_mutants.py` fails only when
the mutant list has.

No model is called and no network is used.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/manifests/statute_mutants_report.json"
RECHECK_REL = "data/manifests/statute_mutants_regeneration_only.json"
REGENERATION_ONLY = ROOT / RECHECK_REL
# Version of the file `--regeneration-only` writes. 1 (no `schema_version` key): the test that
# checks the file was among the tests run. 2: it is not, and the copies do not hold the file.
REGENERATION_ONLY_SCHEMA = 2
# The one test file that may read the recheck file. Never in ENGINE_TESTS.
RECHECK_CHECK_FILE = "tests/test_regeneration_only_manifest.py"
# How code refers to the recheck file: its name in a string, or one of these names of this script.
RECHECK_FILE_STEM = "statute_mutants_regeneration_only"
RECHECK_NAMES = ("REGENERATION_ONLY", "RECHECK_REL", "regeneration_only_staleness")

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
# Builds `test_frozen` items. A mutation run stays on dev and val_cal, so it is not run.
FROZEN_TEST = (
    "tests/test_determinism_and_leakage.py::test_guard_gb_zero_overlap_and_minhash_below_half"
)
TESTS_NOT_RUN = (ANCHOR_TEST, FROZEN_TEST)
PYTEST_TIMEOUT_S = 3600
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


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [line for line in out.splitlines() if line and (ROOT / line).is_file()]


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
        RECHECK_CHECK_FILE,
    ):
        if (ROOT / own_test).exists():
            shutil.copyfile(ROOT / own_test, dest / own_test)


def _pytest(tree: Path, targets: tuple[str, ...], skip: tuple[str, ...] = ()) -> list[str]:
    """Node ids that fail or error in `tree`. Tests in `skip` are deselected."""
    present = tuple(t for t in targets if (tree / t).exists()) if targets else ()
    deselect = [arg for test in (*TESTS_NOT_RUN, *skip) for arg in ("--deselect", test)]
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *deselect, *present],
            cwd=tree,
            capture_output=True,
            text=True,
            timeout=PYTEST_TIMEOUT_S,
            env={"PYTHONPATH": str(tree / "src"), "PATH": "/usr/bin:/bin", "HOME": str(tree)},
        )
    except subprocess.TimeoutExpired:
        # Not a verdict: a hang and a loaded machine look the same from here.
        raise SystemExit(
            f"pytest did not finish in {PYTEST_TIMEOUT_S}s in {tree}; rerun to resume"
        ) from None
    failed = []
    for line in proc.stdout.splitlines():
        if line.startswith(("FAILED ", "ERROR ")):
            failed.append(line.split(" ", 1)[1].split(" - ", 1)[0].strip())
    if proc.returncode not in (0, 1):
        failed.append(f"pytest exited {proc.returncode}: {proc.stdout[-300:]}{proc.stderr[-300:]}")
    return sorted(set(failed))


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


def _run(
    mutant: tuple[str, str, str, str, str, str] | None,
    targets: tuple[str, ...],
    skip: tuple[str, ...] = (),
    without: tuple[str, ...] = (),
) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="statute-mutant-") as tmp:
        tree = Path(tmp)
        _prepare(tree, mutant, without)
        return _pytest(tree, targets, skip)


def mutated_file_sha256(root: Path = ROOT) -> dict[str, str]:
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in MUTATED_FILES}


def report_staleness(root: Path = ROOT) -> list[str]:
    """Why the committed report is not evidence about this tree; empty when it is."""
    path = root / REPORT.relative_to(ROOT)
    if not path.exists():
        return ["no report file"]
    report = json.loads(path.read_text(encoding="utf-8"))
    why = []
    if report.get("mutants_sha256") != mutants_sha256():
        why.append("the mutant list changed")
    recorded = report.get("mutated_file_sha256", {})
    why += [f"{rel} changed" for rel, sha in mutated_file_sha256(root).items() if recorded.get(rel) != sha]
    return why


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
    path = root / RECHECK_REL
    if not path.exists():
        return ["no recheck file"]
    recheck = json.loads(path.read_text(encoding="utf-8"))
    why = []
    if recheck.get("schema_version") != REGENERATION_ONLY_SCHEMA:
        why.append(
            f"schema version {recheck.get('schema_version', 1)}, "
            f"this script writes {REGENERATION_ONLY_SCHEMA}"
        )
    if recheck.get("mutants_sha256") != mutants_sha256():
        why.append("the mutant list changed")
    report = root / REPORT.relative_to(ROOT)
    if not report.exists() or (
        hashlib.sha256(report.read_bytes()).hexdigest() != recheck.get("report_sha256")
    ):
        why.append("the report whose list it plants changed")
    recorded = {**recheck.get("mutated_file_sha256", {}), **recheck.get("test_file_sha256", {})}
    for rel, sha in recorded.items():
        now = root / rel
        if not now.exists() or hashlib.sha256(now.read_bytes()).hexdigest() != sha:
            why.append(f"{rel} changed")
    return why


def recheck_readers(root: Path = ROOT, files: tuple[str, ...] = ENGINE_TESTS) -> list[str]:
    """Files among `files` whose code refers to the recheck file. Docstrings are not code.

    A test that reads the file `--regeneration-only` writes says something about the file as it
    was before the run, so it is not run there. This is how the mode knows none is.
    """
    found = []
    for rel in files:
        path = root / rel
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                first = node.body[0] if node.body else None
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docstrings.add(id(first.value))
        for node in ast.walk(tree):
            if (
                (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, (str, bytes))
                    and id(node) not in docstrings
                    and RECHECK_FILE_STEM in (
                        node.value if isinstance(node.value, str) else node.value.decode("latin-1")
                    )
                )
                or (isinstance(node, ast.Name) and node.id in RECHECK_NAMES)
                or (isinstance(node, ast.Attribute) and node.attr in RECHECK_NAMES)
                or (isinstance(node, ast.alias) and node.name.split(".")[-1] in RECHECK_NAMES)
            ):
                found.append(rel)
                break
    return found


def regeneration_only_manifest(
    report_bytes: bytes, control: list[str], failed_by_id: dict[str, list[str]]
) -> dict:
    """What `--regeneration-only` writes, from the report and the pytest outcomes alone.

    Nothing here reads the recheck file. A failure of a test of `RECHECK_CHECK_FILE` is refused:
    that file is not run, so such a node id can only come from a list changed by hand.
    """
    report = json.loads(report_bytes.decode("utf-8"))
    ids = report["killed_only_by_regeneration_gate"]
    if list(failed_by_id) != ids:
        raise ValueError(f"outcomes are for {list(failed_by_id)}, the report lists {ids}")
    for test in [*control, *(t for tests in failed_by_id.values() for t in tests)]:
        if test.split("::", 1)[0] == RECHECK_CHECK_FILE:
            raise ValueError(f"{test} checks the recheck file and is never run by the recheck")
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
            "file run refers to it, and the tests that check it are in check_file_not_run"
        ),
        "check_file_not_run": RECHECK_CHECK_FILE,
        "files_left_out_of_every_copy": [RECHECK_REL],
        "report_sha256": hashlib.sha256(report_bytes).hexdigest(),
        "mutants_sha256": mutants_sha256(),
        "mutated_file_sha256": mutated_file_sha256(),
        "test_file_sha256": {
            rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            for rel in ENGINE_TESTS
            if (ROOT / rel).exists()
        },
        "tests_not_run": {
            ANCHOR_TEST: "fails on every mutant by construction",
            FROZEN_TEST: "generates test_frozen items",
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


def _regeneration_only(out_path: Path = REGENERATION_ONLY) -> int:
    """Plant the report's regeneration-only mutants; record the tests that state a rule."""
    report_bytes = REPORT.read_bytes()
    report = json.loads(report_bytes.decode("utf-8"))
    if report.get("mutants_sha256") != mutants_sha256():
        print("the mutant list changed since the report; its ids name other mutants", file=sys.stderr)
        return 1
    if RECHECK_CHECK_FILE in ENGINE_TESTS:
        print(f"{RECHECK_CHECK_FILE} checks the recheck file and cannot be run by it", file=sys.stderr)
        return 1
    readers = recheck_readers()
    if readers:
        print(
            f"test files the recheck runs refer to the file it writes: {readers}; "
            f"move those tests to {RECHECK_CHECK_FILE}",
            file=sys.stderr,
        )
        return 1
    by_id = {m[0]: m for m in MUTANTS}
    without = (RECHECK_REL,)
    control = _run(None, ENGINE_TESTS, REGENERATION_GATES, without)
    print(f"control: {len(control)} engine tests fail without a behaviour change", flush=True)
    failed_by_id: dict[str, list[str]] = {}
    for mid in report["killed_only_by_regeneration_gate"]:
        failed_by_id[mid] = _run(by_id[mid], ENGINE_TESTS, REGENERATION_GATES, without)
        killed = any(t not in control for t in failed_by_id[mid])
        print(mid, "killed" if killed else "STILL ONLY A REGENERATION GATE", flush=True)
    out = regeneration_only_manifest(report_bytes, control, failed_by_id)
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


def _journal_add(path: Path, key: str, value: object) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
        handle.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="anchors and report staleness only")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--only", default="", help="comma-separated ids; engine tests only")
    parser.add_argument("--fresh", action="store_true", help="ignore the journal of a stopped run")
    parser.add_argument("--recheck", action="store_true", help="replant the report's survivors")
    parser.add_argument(
        "--regeneration-only",
        action="store_true",
        help="replant the report's regeneration-only mutants; writes its own file",
    )
    parser.add_argument(
        "--summarise", action="store_true", help="rewrite the report's summary from its rows"
    )
    args = parser.parse_args()

    bad = anchors_apply()
    if bad:
        print(f"anchors do not apply: {bad}", file=sys.stderr)
        return 1
    if args.check:
        print(f"{len(MUTANTS)} mutants, every anchor occurs exactly once")
        stale = report_staleness()
        stale_recheck = regeneration_only_staleness()
        for path, why in ((REPORT, stale), (REGENERATION_ONLY, stale_recheck)):
            if why:
                print(f"{path.relative_to(ROOT)} is stale: {'; '.join(why)}", file=sys.stderr)
            else:
                print(f"{path.relative_to(ROOT)} was made from the current mutant list and files")
        return 1 if stale or stale_recheck else 0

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
                print(mutant[0], mutant[3], json.dumps(_run(mutant, ENGINE_TESTS)), flush=True)
        return 0

    journal = Path(tempfile.gettempdir()) / f"statute_mutants_{_tree_key()[:16]}.jsonl"
    if args.fresh and journal.exists():
        journal.unlink()
    done = _journal_read(journal)
    if done:
        print(f"resuming from {journal}: {len(done)} entries", flush=True)

    if "control" in done:
        byte_gates = list(done["control"])
    else:
        byte_gates = _run(None, ())
        _journal_add(journal, "control", byte_gates)
    print(f"control: {len(byte_gates)} tests fail without a behaviour change", flush=True)

    def one(mutant: tuple[str, str, str, str, str, str]) -> dict:
        if mutant[0] in done:
            row = dict(done[mutant[0]])
            print(row["id"], "killed" if row["killed_by_behaviour_test"] else "SURVIVED", "(journal)", flush=True)
            return row
        failed = _run(mutant, ENGINE_TESTS)
        behaviour = [t for t in failed if t not in byte_gates]
        stage = "engine_tests"
        if all(t in REGENERATION_GATES for t in behaviour):
            # Nothing failed, or only a regeneration gate did: the whole suite decides.
            failed = _run(mutant, ())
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
        _journal_add(journal, row["id"], row)
        print(row["id"], "killed" if behaviour else "SURVIVED", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(one, MUTANTS))

    report = {
        "what": "one statutory error planted at a time; which tests fail on behaviour",
        "mutants_sha256": mutants_sha256(),
        "mutated_file_sha256": mutated_file_sha256(),
        "splits_generated_by_the_tests_run": ["dev", "val_cal"],
        "tests_not_run": {
            ANCHOR_TEST: "fails on every mutant by construction",
            FROZEN_TEST: "generates test_frozen items",
        },
        "python": platform.python_version(),
        "control_failures_not_counted_as_kills": byte_gates,
        "full_suite_run_on": "every mutant that failed no engine test file on behaviour, or only a regeneration gate",
        "rows": rows,
    }
    _write(report)
    print(f"{report['n_mutants']} mutants, {report['n_survived']} survived: {report['survivors']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
