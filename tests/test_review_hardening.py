"""Hardening of the review workflow (DECISIONS.md D058): bound, orders, import, resolution, kits.

No reviewer has answered. Every response here is written by `review_dry_run.scripted_response`
in memory or in a temporary directory. Nothing in this file is evidence about the gold.
"""

from __future__ import annotations

import copy
import hashlib
import json
import zipfile
from decimal import Decimal
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path

import pytest

from contabench.validators import error_bound as eb
from contabench.validators import review_dry_run as dr
from contabench.validators import review_pack as rp
from contabench.validators import review_packaging as pk
from contabench.validators import review_randomization as rr
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
ALPHA = Fraction(1, 20)


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


@pytest.fixture(scope="module")
def controls(pack, population):
    return dr.run_controls(pack, population)


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _cdf(k: int, n: int, p: Fraction) -> Fraction:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


# --- error bound ---------------------------------------------------------------------------


def test_upper_bound_matches_an_independent_exact_search_for_every_small_count() -> None:
    step = Fraction(1, eb.GRID)
    for n in range(1, 13):
        for k in range(n):
            bound = Fraction(eb.upper_bound(k, n))
            assert _cdf(k, n, bound) <= ALPHA < _cdf(k, n, bound - step), (k, n)


def test_zero_error_bound_is_the_closed_form() -> None:
    for n in (1, 2, 22, 68, 149, 200, 236):
        u = int(eb.upper_bound(0, n) * eb.GRID)
        assert (eb.GRID - u) ** n * 20 <= eb.GRID**n < (eb.GRID - u + 1) ** n * 20


def test_lower_bound_is_the_upper_bound_of_the_complement() -> None:
    for n in (5, 12, 40):
        for k in range(n + 1):
            assert eb.lower_bound(k, n) == 1 - eb.upper_bound(n - k, n), (k, n)


def test_upper_bound_covers_the_true_rate_at_least_as_often_as_registered() -> None:
    """For a true rate p, the chance the bound falls below p is at most 1 - confidence."""
    for n in (4, 9, 15):
        bounds = [Fraction(eb.upper_bound(k, n)) for k in range(n + 1)]
        for p in (Fraction(i, 40) for i in range(1, 40)):
            missed = sum(
                comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1) if bounds[k] < p
            )
            assert missed <= ALPHA, (n, p)


def test_bound_is_monotone_in_errors_sample_and_confidence() -> None:
    for n in (10, 30):
        row = [eb.upper_bound(k, n) for k in range(n + 1)]
        assert row == sorted(row)
        assert all(eb.upper_bound(k, n + 1) <= eb.upper_bound(k, n) for k in range(n))
    assert (
        eb.upper_bound(1, 50, Decimal("0.90"))
        < eb.upper_bound(1, 50)
        < eb.upper_bound(1, 50, Decimal("0.99"))
    )


def test_sample_size_and_allowed_errors_agree_with_a_scan() -> None:
    for target, errors in product((Decimal("0.02"), Decimal("0.05"), Decimal("0.10")), (0, 1)):
        n = eb.min_sample_size(target, errors)
        scan = next(m for m in range(max(errors, 1), 400) if eb.upper_bound(errors, m) < target)
        assert n == scan
    for n in (22, 68, 200):
        allowed = eb.max_errors_allowed(n, Decimal("0.10"))
        scan = [k for k in range(n + 1) if eb.upper_bound(k, n) < Decimal("0.10")]
        assert allowed == (max(scan) if scan else None)


def test_design_table_in_the_manifest_is_the_calculator(pack) -> None:
    design = pack.manifest["error_bound_design"]
    for block in design["samples"].values():
        for k, bound in block["upper_bound_by_errors"].items():
            assert bound == str(eb.upper_bound(int(k), block["n"]))
        for target, allowed in block["max_errors_below_target"].items():
            assert allowed == eb.max_errors_allowed(block["n"], Decimal(target))
    gate = str(rp.GATE_UPPER_BOUND_BELOW)
    pooled = design["samples"]["pooled_random"]
    assert pooled["max_errors_below_target"][gate] == eb.max_errors_allowed(
        rp.N_RANDOM, rp.GATE_UPPER_BOUND_BELOW
    )


def test_hoeffding_condition_is_right_about_unequal_rates_and_wrong_without_it() -> None:
    """Exact check of `mixture_bound_is_conservative` on sums of unequal Bernoulli trials."""

    def mixture_cdf(c: int, probs: list[Fraction]) -> Fraction:
        dist = [Fraction(1)]
        for p in probs:
            dist = [
                (dist[i] if i < len(dist) else 0) * (1 - p) + (dist[i - 1] * p if i else 0)
                for i in range(len(dist) + 1)
            ]
        return sum(dist[: c + 1])

    seen_reverse = False
    for low, high, n_low, n_high in product(
        (Fraction(1, 20), Fraction(1, 5)), (Fraction(1, 2), Fraction(9, 10)), (3, 6), (2, 6)
    ):
        probs = [low] * n_low + [high] * n_high
        n, mean = len(probs), sum(probs) / len(probs)
        for c in range(n):
            if c <= n * mean - 1:
                assert mixture_cdf(c, probs) <= _cdf(c, n, mean), (probs, c)
            elif c >= n * mean and mixture_cdf(c, probs) > _cdf(c, n, mean):
                seen_reverse = True
    assert seen_reverse  # outside the condition the binomial can be the tighter one
    assert eb.mixture_bound_is_conservative(0, 200, eb.upper_bound(0, 200))
    assert not eb.mixture_bound_is_conservative(0, 1, eb.upper_bound(0, 1))


def test_finite_population_reading_is_exact_and_never_looser_than_the_binomial() -> None:
    for population, n, k in ((30, 10, 0), (30, 10, 2), (50, 20, 1), (910, 200, 0), (910, 200, 1)):
        wrong = eb.finite_population_upper_errors(k, n, population)

        def cdf(bad: int, population: int = population, n: int = n, k: int = k) -> Fraction:
            return Fraction(
                sum(comb(bad, i) * comb(population - bad, n - i) for i in range(k + 1)),
                comb(population, n),
            )

        assert cdf(wrong) > ALPHA >= cdf(wrong + 1)
        assert eb.finite_population_report(k, n, population)["binomial_is_not_tighter"]
    assert eb.finite_population_upper_errors(5, 5, 5) == 5
    with pytest.raises(eb.BoundInputError):
        eb.finite_population_upper_errors(0, 10, 9)


def test_finite_population_reading_is_in_the_manifest_and_is_not_the_gate(pack) -> None:
    block = pack.manifest["finite_population_reading"]
    assert block["note"].startswith("Not the gate.")
    for k, row in block["by_errors"].items():
        assert row == eb.finite_population_report(
            int(k), rp.N_RANDOM, pack.manifest["population"]["n_items"], rp.GATE_CONFIDENCE
        )


# --- reviewer orders -----------------------------------------------------------------------


def test_orders_are_recomputed_from_the_seed_without_the_pack_code(pack) -> None:
    ids = sorted(row["review_id"] for row in pack.key_rows)
    seed = pack.manifest["sample"]["seed"]
    for slot, block in pack.manifest["reviewers"].items():
        again = sorted(
            ids, key=lambda rid: hashlib.sha256(f"{seed}|order|{slot}|{rid}".encode()).hexdigest()
        )
        assert block["order"] == again
        assert (
            block["order_sha256"] == hashlib.sha256(("\n".join(again) + "\n").encode()).hexdigest()
        )


def test_registered_orders_pass_the_audit_and_the_audit_is_committed(pack) -> None:
    audit = pack.randomization_audit
    assert audit["passed"] and audit["flags"] == [] and audit["structure_problems"] == []
    assert set(audit["orders"]) == {rr.FILE_ORDER, *rp.REVIEWER_SLOTS}
    assert audit["labels"] == ["cluster", "family", "part", "subtask", "year"]
    committed = json.loads((rp.PACK_DIR / rp.RANDOMIZATION_AUDIT_NAME).read_text("utf-8"))
    assert committed == audit
    clusters = audit["random_part_clusters"]
    assert clusters["items"] == rp.N_RANDOM
    assert sum(int(k) * v for k, v in clusters["clusters_by_items_drawn"].items()) == rp.N_RANDOM


def test_audit_statistics_on_orders_whose_answer_is_known() -> None:
    order = ["a", "b", "c", "d", "e", "f"]
    label = dict(zip(order, "xxxyyy", strict=True))
    assert rr.adjacent_same(order, label) == 4 and rr.longest_run(order, label) == 3
    assert rr.largest_centre_shift(order, label) == Fraction(3, 2) / 6
    mixed = ["a", "d", "b", "e", "c", "f"]
    assert rr.adjacent_same(mixed, label) == 0 and rr.longest_run(mixed, label) == 1
    assert rr.footrule(order, order) == 0 and rr.footrule(order, order[::-1]) == 18
    assert rr.shared_adjacent(order, order[::-1]) == 5 and rr.same_position(order, mixed) == 2
    with pytest.raises(rr.RandomizationInputError):
        rr.audit_orders(1, ["a", "a", "b", "c"], {}, {})


def test_reference_draws_do_not_reuse_a_reviewer_order(pack) -> None:
    ids = sorted(row["review_id"] for row in pack.key_rows)
    seed = pack.manifest["sample"]["seed"]
    registered = [tuple(block["order"]) for block in pack.manifest["reviewers"].values()]
    draws = {
        tuple(o) for tag in ("single", "partner") for o in rr.reference_orders(seed, ids, 50, tag)
    }
    assert len(draws) == 100 and not draws & set(registered)


# --- kits ----------------------------------------------------------------------------------


def test_kit_checksums_archive_and_committed_block_agree(pack, tmp_path) -> None:
    committed = json.loads((rp.PACK_DIR / rp.KITS_NAME).read_text("utf-8"))
    assert committed == pack.kits
    for slot in rp.REVIEWER_SLOTS:
        files = rp.render_kit(pack, slot)
        sums = pk.parse_sha256sums(files[pk.SUMS_NAME])
        assert sums == {n: pk.sha256_text(t) for n, t in files.items() if n != pk.SUMS_NAME}
        archive = rp.kit_archive(pack, slot)
        assert archive == rp.kit_archive(pack, slot)
        assert pk.read_zip(archive) == files
        block = pack.kits["slots"][slot]
        assert block["archive_sha256"] == hashlib.sha256(archive).hexdigest()
        assert block["files"] == {n: pk.sha256_text(t) for n, t in files.items()}
        with zipfile.ZipFile(tmp_path / f"{slot}.zip", "w") as _:
            pass
    out = tmp_path / "kit_A"
    rp.write_kit(pack, "A", out)
    assert rp.kit_problems(pack, "A", out) == []
    assert (tmp_path / "kit_revisor_A.zip").read_bytes() == rp.kit_archive(pack, "A")
    assert rp.kit_problems(pack, "B", out)
    with pytest.raises(rp.ReviewPackError):
        rp.write_kit(pack, "A", out)  # a kit is never written over
    (out / "key.jsonl").write_text("x", encoding="utf-8")
    assert any("key.jsonl" in p for p in rp.kit_problems(pack, "A", out))
    with pytest.raises(ValueError):
        pk.parse_sha256sums("abc  file\n")


def test_instructions_are_bound_into_the_kit_checksums(pack) -> None:
    text = rp.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    assert pack.kits["instructions_sha256"] == pk.sha256_text(text)
    assert "SHA256SUMS" in text and "sem BOM" in text


# --- import --------------------------------------------------------------------------------


def test_parser_never_fails_with_anything_but_its_own_error(pack, population) -> None:
    """Every node of a response replaced by every kind of value: refused or accepted, no crash."""
    good = dr.scripted_response(pack, population, "A")
    good["items"] = good["items"][:1] + good["items"][1:]
    junk = [None, 1, "x", [], {}, True, Decimal("1.5"), [[]], {"a": 1}, [{}]]
    paths: list[tuple] = [(k,) for k in good]
    paths += [("reviewer", k) for k in good["reviewer"]]
    paths += [("conventions", 0), *[("conventions", 0, k) for k in good["conventions"][0]]]
    paths += [("items", 0), *[("items", 0, k) for k in good["items"][0]]]
    paths += [("items", 0, "answers", k) for k in good["items"][0]["answers"]]
    refused = 0
    for path, value in product(paths, junk):
        bad = copy.deepcopy(good)
        node = bad
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        text = (
            json.dumps(bad, default=str)
            if not isinstance(value, Decimal)
            else json.dumps(bad, default=float)
        )
        try:
            rs.parse_response(text, pack)
        except rs.ReviewInputError:
            refused += 1
    assert refused > len(paths) * 5
    assert rs.field_value_problem("primary_tax_brl", "١٢.٣٤") is not None  # non-ASCII digits


def test_import_takes_a_clean_file_unchanged_and_fixes_it(pack, population, tmp_path) -> None:
    review_dir = tmp_path / "review"
    assert rw.review_status(review_dir, pack)["stage"] == "designed_not_run"
    data = _text(dr.scripted_response(pack, population, "A", professional=True)).encode()
    source = tmp_path / "respostas.json"
    source.write_bytes(data)
    target = rw.import_response(source, pack, review_dir)
    assert target == review_dir / "responses" / "A.json" and target.read_bytes() == data
    receipt = json.loads((review_dir / rw.RECEIPT_NAME).read_text("utf-8"))
    entry = receipt["slots"]["A"]
    assert entry["response_sha256"] == hashlib.sha256(data).hexdigest()
    assert entry["kit_archive_sha256"] == pack.kits["slots"]["A"]["archive_sha256"]
    assert rw.import_response(source, pack, review_dir) == target  # same bytes: nothing to do
    status = rw.review_status(review_dir, pack)
    assert status["stage"] == "collecting_responses" and status["problems"] == []

    same_name = dr.scripted_response(pack, population, "B", professional=True)
    same_name["reviewer"]["pseudonym"] = "fixture-A"
    source.write_bytes(_text(same_name).encode())
    with pytest.raises(rs.ReviewInputError, match="same pseudonym"):
        rw.import_response(source, pack, review_dir)
    assert not (review_dir / "responses" / "B.json").exists()

    source.write_bytes(
        _text(dr.scripted_response(pack, population, "B", professional=True)).encode()
    )
    rw.import_response(source, pack, review_dir)
    assert rw.review_status(review_dir, pack)["stage"] == "answers_fixed_worksheet_not_written"
    (review_dir / rw.ADJUDICATION_NAME).write_text('{"items": [{"verdict": null}]}', "utf-8")
    assert rw.review_status(review_dir, pack)["stage"] == "resolution_in_progress"
    with pytest.raises(rs.ReviewInputError, match="gold has been shown"):
        rw.import_response(source, pack, review_dir)
    target.write_bytes(data.replace(b"sem_opiniao", b"concordo", 1))
    assert any(rw.RECEIPT_NAME in p for p in rw.review_status(review_dir, pack)["problems"])


def test_a_finished_round_is_archived_with_checksums_and_tampering_shows(
    pack, population, tmp_path
) -> None:
    review_dir = tmp_path / "review"
    source = tmp_path / "respostas.json"
    texts = {}
    for slot in ("A", "B"):
        texts[f"{slot}.json"] = _text(
            dr.scripted_response(pack, population, slot, professional=True)
        )
        source.write_bytes(texts[f"{slot}.json"].encode())
        rw.import_response(source, pack, review_dir)
    with pytest.raises(rs.ReviewInputError):
        rw.archive_round(review_dir, rp.PACK_DIR, "0" * 40)  # no report yet
    report = rs.build_report(pack, population, texts, None, "")
    (review_dir / rw.REPORT_NAME).write_text(rs.render_report(report), encoding="utf-8")
    assert rw.review_status(review_dir, pack)["stage"] == "reported"
    with pytest.raises(rs.ReviewInputError):
        rw.archive_round(review_dir, rp.PACK_DIR, "HEAD")
    target = rw.archive_round(review_dir, rp.PACK_DIR, "0" * 40)
    assert target.name == "01" and rw.round_problems(target) == []
    status = rw.review_status(review_dir, pack)
    assert status["stage"] == "designed_not_run" and status["archived_rounds"] == ["01"]
    assert status["problems"] == []
    (target / "report.json").write_text("{}", encoding="utf-8")
    assert any("changed after" in p for p in rw.review_status(review_dir, pack)["problems"])


# --- negative controls ---------------------------------------------------------------------


def test_every_negative_control_holds_and_the_committed_file_is_current(controls) -> None:
    assert controls["all_held"], [c["control"] for c in controls["controls"] if not c["held"]]
    assert controls["evidence_status"] == "scripted_negative_controls_not_a_review"
    assert dr.DRY_RUN_PATH.read_text(encoding="utf-8") == dr.render(controls)
    limit = controls["limits_demonstrated"][0]
    assert limit["observed"]["gate_passed"] is True  # stated, not hidden: a label is believed


def test_no_scripted_file_and_no_dry_run_output_is_under_data_review() -> None:
    assert not rw.REVIEW_DIR.exists() or not any(
        b"scripted_test_fixture" in p.read_bytes() or b"fixture-" in p.read_bytes()
        for p in rw.REVIEW_DIR.rglob("*.json")
    )
    assert rw.review_status(rw.REVIEW_DIR, rp.build_review_pack())["problems"] == []


def test_protocol_and_contract_name_what_this_file_checks() -> None:
    protocol = (ROOT / "docs" / "REVIEW_PROTOCOL.md").read_text(encoding="utf-8")
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("review-import", "review-status", "review-kit-verify", "review-dry-run"):
        assert f"make {target}" in protocol and f"\n{target}:" in makefile
    for word in (
        "reviewer_positions",
        "reviewers_split_after_unblinding",
        "pooled_before_resolution",
    ):
        assert word in protocol
    assert "D058" in contracts and "randomization_audit.json" in contracts
