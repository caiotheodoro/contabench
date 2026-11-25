"""Differential fuzzer against RFB MIT `calculadora-rtc-regime-regular` (live) and offline invariants.

The offline mode checks internal algebraic invariants only; it is not evidence of agreement
with Receita Federal. Only the live mode compares against RFB code.
"""

from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from contabench.rules import transition as transition_module
from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import evaluate_simples
from contabench.rules.tables import NCM_CLIFF_TABLE
from contabench.rules.transition import evaluate_transition, reform_nominal_rates_pp
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    OFFICIAL_BASELINE_SCHEDULE,
    q_brl,
    q_fiscal,
)


def _offline_invariants(n: int, seed: int) -> dict[str, Any]:
    """Run n seeded statutory invariant checks verifying R$ 0.00 mathematical consistency."""
    rng = random.Random(seed)
    failures: list[str] = []

    # 1. Exact PGDAS-D official worked reference checks (Anexo I, III, V + Fator R cliff)
    # Example A: Anexo I, RBT12=300,000 (Faixa 2: 7.3%, PD=5,940) -> eff=(21,900-5,940)/300,000=0.0532
    gt_a, _ = evaluate_simples(
        {
            "base_annex": "I",
            "subject_to_fator_r": False,
            "rbt12_brl": "300000.00",
            "months_active": 12,
            "rpa_total_brl": "50000.00",
        },
        as_of=date(2025, 6, 15),
    )
    if gt_a["effective_rate"] != "0.053200" or gt_a["das_brl"] != "2660.00":
        failures.append(f"PGDAS-D Anexo I Faixa 2 mismatch: {gt_a}")

    # Example B: Fator R cliff at 27.99% vs 28.00% (Faixa 1: 15.5% vs 6.0%)
    gt_low, _ = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "rbt12_brl": "150000.00",
            "fs12_brl": "41985.00",  # 27.99%
            "months_active": 12,
            "rpa_total_brl": "10000.00",
        },
        as_of=date(2025, 6, 15),
    )
    gt_high, _ = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "rbt12_brl": "150000.00",
            "fs12_brl": "42000.00",  # 28.00%
            "months_active": 12,
            "rpa_total_brl": "10000.00",
        },
        as_of=date(2025, 6, 15),
    )
    if gt_low["annex"] != "V" or gt_low["das_brl"] != "1550.00":
        failures.append(f"Fator R <28% mismatch: {gt_low}")
    if gt_high["annex"] != "III" or gt_high["das_brl"] != "600.00":
        failures.append(f"Fator R >=28% mismatch: {gt_high}")

    # 2. Seeded algebraic invariants across 2025–2033 transition
    for i in range(n):
        v_net = q_brl(Decimal(rng.randint(100, 500_000)))
        op_kind = rng.choice(["goods", "service"])
        base = {
            "operation_kind": op_kind,
            "net_price_ex_tax_brl": str(v_net),
            "regime": rng.choice(["lucro_real", "lucro_presumido"]),
            "legacy_icms_or_iss_rate": "0.18" if op_kind == "goods" else "0.05",
            "legacy_ipi_rate": "0.00",
            "is_zfm_protected_ipi": False,
            "is_export": False,
            "lc214_reduction_pct": rng.choice(["0.00", "0.30", "0.60", "1.00"]),
            "selective_tax_category": "none",
            "accessory_obligations_met": True,
            "prior_stage_tax_paid_brl": "0.00",
            "prior_stage_extinguished": True,
            "is_personal_consumption": False,
            "supplier_is_simples_puro": False,
            "simples_puro_embedded_credit_brl": "0.00",
        }
        r25, _ = evaluate_transition(base, date(2025, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
        r26, _ = evaluate_transition(base, date(2026, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
        r29, _ = evaluate_transition(base, date(2029, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
        r32, _ = evaluate_transition(base, date(2032, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
        r33, _ = evaluate_transition(base, date(2033, 6, 15), OFFICIAL_BASELINE_SCHEDULE)

        # Invariant 1: 2026 cash payable equals 2025 when accessory obligations met (art. 348 waiver)
        if r26["net_cash_payable_brl"] != r25["net_cash_payable_brl"]:
            failures.append(
                f"vec {i}: 2026 waiver violated ({r26['net_cash_payable_brl']} vs {r25['net_cash_payable_brl']})"
            )
            break
        # Invariant 2: 2026 highlighted >= 2025 highlighted (strictly > when reduction < 100%)
        if Decimal(r26["highlighted_tax_brl"]) < Decimal(r25["highlighted_tax_brl"]):
            failures.append(f"vec {i}: 2026 highlighted < 2025")
            break
        # Invariant 3: Legacy tax monotonically falls 2029 -> 2032 -> 2033 (== 0.00)
        if not (
            Decimal(r29["legacy_tax_brl"]) >= Decimal(r32["legacy_tax_brl"])
            and Decimal(r33["legacy_tax_brl"]) == Decimal("0.00")
        ):
            failures.append(f"vec {i}: legacy step-down monotonicity violated")
            break
        # Invariant 4: 2033 por fora exact identity: total_invoice == V_net + CBS + IBS
        expected_tot = q_brl(
            v_net + Decimal(r33["cbs_highlighted_brl"]) + Decimal(r33["ibs_highlighted_brl"])
        )
        if Decimal(r33["total_invoice_brl"]) != expected_tot:
            failures.append(f"vec {i}: 2033 por fora total mismatch")
            break
        # Invariant 5: ISS extinct in 2033
        iss33, _ = evaluate_iss(
            {
                "service_item": "1.01",
                "provider_municipality": "3550308",
                "execution_municipality": "3304557",
                "borrower_municipality": "3106200",
                "service_value_brl": str(v_net),
            },
            as_of=date(2033, 6, 15),
        )
        if iss33["iss_brl"] != "0.00" or iss33["iss_active"]:
            failures.append(f"vec {i}: ISS not extinct in 2033")
            break

    return {
        "mode": "offline_invariants",
        "n_vectors": n,
        "seed": seed,
        "discrepancies": len(failures),
        "sample_failures": failures[:5],
        "passed": len(failures) == 0,
    }


# cClassTrib codes present in our tables that the pinned RFB calculator cannot compute
# (it answers NAO_IMPLEMENTADO / CAL-007). They are excluded from the live comparison and the
# exclusion is written into the receipt: these profiles are NOT verified against RFB.
RFB_NOT_IMPLEMENTED_CCLASSTRIB = frozenset({"620001"})
LIVE_YEARS = (2026, 2027, 2028, 2029, 2030, 2031, 2032, 2033)
BATCH = 50


ENGINE_FILES = (
    "schema.py",
    "rules/transition.py",
    "rules/tables.py",
    "validators/rfb_diff_fuzz.py",
)


def engine_fingerprint() -> str:
    """SHA-256 over the source files the live comparison exercises.

    The committed receipt carries this value; `tests/test_rfb_receipt.py` fails when the engine
    changes without the live fuzz being re-run.
    """
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for rel in ENGINE_FILES:
        digest.update(rel.encode("utf-8"))
        digest.update((root / rel).read_bytes())
    return digest.hexdigest()


def _git_head(repo_dir: Path) -> str:
    """Commit the RFB clone is checked out at (the jar under test was built from it)."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _post_json(url: str, payload: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fuzz_base(rng: random.Random) -> Decimal:
    """Bases mixing uniform centavo values with round values that land on exact rounding ties."""
    kind = rng.random()
    if kind < 0.5:
        return Decimal(rng.randint(100, 50_000_000)) / Decimal(100)
    if kind < 0.8:
        return Decimal(rng.randint(1, 20_000)) * Decimal(10)
    return Decimal(rng.randint(1, 2_000_000)) / Decimal(100) + Decimal("0.05")


def _table_stratum_pairs(db_path: Path) -> list[dict[str, str]]:
    """(NCM, CST, cClassTrib, reduction) rows read from RFB's own tables.

    Only 'Padrão' ad-valorem classifications under CST 000 (integral) or 200 (reduced rate)
    whose CBS / IBS-UF / IBS-Mun reductions coincide are kept (deferral, suspension, monophasic
    and presumed-credit CSTs are not modelled by our engine), so the reduction can be handed to our engine as a single percentage. This stratum
    checks arithmetic and rounding only: the classification comes from RFB, not from us.
    """
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """
            SELECT c.CLTR_CD, s.SITR_CD, a.NCMA_NCM_CD,
                   MIN(r.PERE_VALOR), MAX(r.PERE_VALOR), COUNT(DISTINCT r.PERE_TBTO_ID)
            FROM NCM_APLICAVEL a
            JOIN CLASSIFICACAO_TRIBUTARIA c ON c.CLTR_ID = a.NCMA_CLTR_ID
            JOIN SITUACAO_TRIBUTARIA s ON s.SITR_ID = c.CLTR_SITR_ID
            JOIN PERCENTUAL_REDUCAO r ON r.PERE_CLTR_ID = c.CLTR_ID AND r.PERE_TBTO_ID IN (2, 3, 4)
            WHERE c.CLTR_TIPO_ALIQUOTA = 'Padrão'
              AND s.SITR_CD IN ('000', '200')
              AND a.NCMA_FIM_VIGENCIA IS NULL AND c.CLTR_FIM_VIGENCIA IS NULL
              AND r.PERE_FIM_VIGENCIA IS NULL
            GROUP BY c.CLTR_CD, s.SITR_CD, a.NCMA_NCM_CD
            ORDER BY c.CLTR_CD, a.NCMA_NCM_CD
            """
        ).fetchall()
        pairs: list[dict[str, str]] = []
        for cltr, cst, prefix, red_min, red_max, n_trib in rows:
            if red_min != red_max or n_trib != 3:
                continue
            full = con.execute(
                "SELECT NCM_CD FROM NCM WHERE NCM_CD LIKE ? AND LENGTH(NCM_CD) = 8 "
                "AND NCM_FIM_VIGENCIA >= '2034-01-01' ORDER BY NCM_CD LIMIT 1",
                (f"{prefix}%",),
            ).fetchone()
            if full is None:
                continue
            pairs.append(
                {
                    "ncm": full[0],
                    "cst": cst,
                    "c_class_trib": cltr,
                    "reduction_pct": str(Decimal(str(red_min)) / Decimal(100)),
                    "selective_tax_category": "none",
                }
            )
        return pairs
    finally:
        con.close()


def _profile_stratum_pairs() -> list[dict[str, str]]:
    """Our own hand-encoded NCM -> CST / cClassTrib / reduction / IS profiles."""
    return [
        {
            "ncm": prof.ncm,
            "cst": prof.cst_ibs_cbs,
            "c_class_trib": prof.c_class_trib,
            "reduction_pct": str(prof.lc214_reduction_pct),
            "selective_tax_category": prof.selective_tax_category,
        }
        for prof in NCM_CLIFF_TABLE.values()
        if prof.c_class_trib not in RFB_NOT_IMPLEMENTED_CCLASSTRIB
    ]


def _build_vector(
    idx: int, stratum: str, pair: dict[str, str], rng: random.Random
) -> dict[str, Any]:
    year = rng.choice(LIVE_YEARS)
    schedule = rng.choice([OFFICIAL_BASELINE_SCHEDULE, COUNTERFACTUAL_SENATE_HIGH])
    base = _fuzz_base(rng)
    is_cat = pair["selective_tax_category"]
    ours, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": str(base),
            "regime": "lucro_real",
            "legacy_icms_or_iss_rate": "0.00",
            "lc214_reduction_pct": pair["reduction_pct"],
            "selective_tax_category": is_cat,
            "accessory_obligations_met": True,
        },
        as_of=date(year, 6, 15),
        rate_schedule=schedule,
    )
    item: dict[str, Any] = {
        "numero": idx,
        "ncm": pair["ncm"],
        "cst": pair["cst"],
        "cClassTrib": pair["c_class_trib"],
        "quantidade": 1,
        "unidade": "UN",
    }
    with_is = is_cat != "none" and year >= 2027
    if with_is:
        # With Imposto Seletivo the IBS/CBS base is derived by RFB as vBCIS + vIS.
        item["impostoSeletivo"] = {
            "cst": "000",
            "cClassTrib": "000001",
            "baseCalculo": str(base),
            "quantidade": 1,
            "unidade": "UN",
        }
    else:
        item["baseCalculo"] = str(base)
    if year >= 2027:
        # Reference rates exist in RFB data only for 2026; later years take explicit rates,
        # exactly as contabench passes an explicit RateSchedule.
        nominal = reform_nominal_rates_pp(year, schedule)
        aliq: dict[str, Any] = {
            "cbs": str(nominal["cbs"]),
            "ibsEstadual": str(nominal["ibs_uf"]),
            "ibsMunicipal": str(nominal["ibs_mun"]),
        }
        if with_is:
            aliq["impostoSeletivo"] = {
                "adValorem": str(schedule.selective_tax_rates[is_cat] * Decimal(100))
            }
        item["aliquotasNominais"] = aliq
    return {
        "stratum": stratum,
        "year": year,
        "schedule_id": schedule.schedule_id,
        "pair": pair,
        "base": str(base),
        "item": item,
        "ours": {
            "vBC": str(q_fiscal(base + Decimal(ours["is_highlighted_brl"]))),
            "vIS": ours["is_highlighted_brl"],
            "vCBS": ours["cbs_highlighted_brl"],
            "vIBS": ours["ibs_highlighted_brl"],
            "pRedAliq": str(Decimal(pair["reduction_pct"]) * Decimal(100)),
        },
    }


def _extract_rfb(obj: dict[str, Any]) -> dict[str, str]:
    trib = obj.get("tribCalc", {})
    grp = trib.get("IBSCBS", {}).get("gIBSCBS", {})
    return {
        "vBC": grp.get("vBC", "0.00"),
        "vIS": trib.get("IS", {}).get("vIS", "0.00"),
        "vCBS": grp.get("gCBS", {}).get("vCBS", "0.00"),
        "vIBS": grp.get("vIBS", "0.00"),
        "pRedAliq": grp.get("gCBS", {}).get("gRed", {}).get("pRedAliq", "0.00"),
    }


def _live_rfb_diff_fuzz(n: int, seed: int, regular_url: str, db_path: Path) -> dict[str, Any]:
    """Differential-fuzz reform-side CBS / IBS / IS against RFB `calculadora-rtc-regime-regular`.

    Scope (also written into the receipt): the RFB calculator computes CBS, IBS and Imposto
    Seletivo only. Legacy ICMS / ISS / PIS / COFINS / IPI, the Simples Nacional DAS, credit
    appropriation and the art. 348 cash waiver have no RFB counterpart and are NOT covered.
    """
    rng = random.Random(seed)
    endpoint = f"{regular_url.rstrip('/')}/api/calculadora/observabilidade/regime-geral"
    strata = {"profile": _profile_stratum_pairs(), "table": _table_stratum_pairs(db_path)}
    vectors: list[dict[str, Any]] = []
    for i in range(n):
        stratum = "profile" if i % 2 == 0 else "table"
        vectors.append(_build_vector(i + 1, stratum, rng.choice(strata[stratum]), rng))

    discrepancies: list[dict[str, Any]] = []
    rejected: dict[str, int] = {}
    rejected_samples: list[dict[str, Any]] = []
    compared = {"profile": 0, "table": 0}
    digest = hashlib.sha256()

    by_year: dict[int, list[dict[str, Any]]] = {}
    for vec in vectors:
        by_year.setdefault(vec["year"], []).append(vec)
    for year in sorted(by_year):
        group = by_year[year]
        for start in range(0, len(group), BATCH):
            chunk = group[start : start + BATCH]
            payload = {
                "id": f"cb-fuzz-{seed}-{year}-{start}",
                "versao": "1.0.0",
                "dhFatoGerador": f"{year}-06-15T12:00:00-03:00",
                "municipio": 3550308,
                "uf": "SP",
                "itens": [v["item"] for v in chunk],
            }
            try:
                out = _post_json(endpoint, payload)
            except (URLError, OSError) as exc:
                return {
                    "mode": "live_rfb",
                    "passed": False,
                    "error": f"RFB calculator endpoint unreachable at {endpoint}: {exc}",
                }
            by_num = {o["nObj"]: o for o in out.get("objetos", [])}
            for vec in chunk:
                obj = by_num.get(vec["item"]["numero"], {})
                state = obj.get("estadoItem", "MISSING")
                if state not in ("CALCULADO", "CALCULO_SIMULADO"):
                    codes = ",".join(e.get("code", "?") for e in obj.get("erros", [])) or "none"
                    key = f"{vec['stratum']}:{state}:{codes}"
                    rejected[key] = rejected.get(key, 0) + 1
                    if len(rejected_samples) < 10:
                        rejected_samples.append({"key": key, "pair": vec["pair"]})
                    continue
                rfb = _extract_rfb(obj)
                compared[vec["stratum"]] += 1
                digest.update(
                    json.dumps([vec["item"], vec["year"], rfb], sort_keys=True).encode("utf-8")
                )
                diff = {
                    k: {"rfb": rfb[k], "ours": vec["ours"][k]}
                    for k in rfb
                    if Decimal(rfb[k]) != Decimal(vec["ours"][k])
                }
                if diff:
                    discrepancies.append(
                        {
                            "stratum": vec["stratum"],
                            "year": vec["year"],
                            "schedule_id": vec["schedule_id"],
                            "pair": vec["pair"],
                            "base": vec["base"],
                            "diff": diff,
                        }
                    )

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        db_version = con.execute(
            "SELECT VRBD_VERSAO_BASE_DADO, VRBD_DATA FROM VERSAO_BASE_DADO "
            "ORDER BY VRBD_ID DESC LIMIT 1"
        ).fetchone()
    finally:
        con.close()
    profile_rejected = sum(c for k, c in rejected.items() if k.startswith("profile:"))
    n_compared = compared["profile"] + compared["table"]
    return {
        "mode": "live_rfb",
        "regular_url": regular_url,
        "engine_sha256": engine_fingerprint(),
        "rfb_repo": "ReceitaFederal/calculadora-rtc-regime-regular",
        "rfb_commit_sha": _git_head(db_path.parents[2]),
        "rfb_db_version": {"version": db_version[0], "date": db_version[1]},
        "seed": seed,
        "n_vectors": n,
        "n_compared": n_compared,
        "compared_by_stratum": compared,
        "pairs_by_stratum": {k: len(v) for k, v in strata.items()},
        "fields_compared": ["vBC", "vIS", "vCBS", "vIBS", "pRedAliq"],
        "tolerance_brl": "0.00",
        "rfb_rejected": dict(sorted(rejected.items())),
        "rfb_rejected_samples": rejected_samples,
        "excluded_not_implemented_by_rfb": sorted(RFB_NOT_IMPLEMENTED_CCLASSTRIB),
        "not_covered": [
            "legacy ICMS/ISS/PIS/COFINS/IPI",
            "Simples Nacional DAS (LC 123 progressive formula, Fator R, sublimite)",
            "credit appropriation (arts. 47, 57)",
            "art. 348 cash waiver",
            "ISS situs and withholding",
        ],
        "vector_stream_sha256": digest.hexdigest(),
        "discrepancies": len(discrepancies),
        "sample_failures": discrepancies[:10],
        "passed": len(discrepancies) == 0 and profile_rejected == 0 and n_compared > 0,
    }


def _negative_control(seed: int, regular_url: str, db_path: Path) -> dict[str, Any]:
    """Re-run 1,000 vectors with our engine forced back to half-up rounding.

    A fuzzer that cannot see a known-wrong engine proves nothing; the live gate passes only if
    this deliberately broken variant is caught.
    """
    original = transition_module.q_fiscal
    transition_module.q_fiscal = q_brl
    try:
        broken = _live_rfb_diff_fuzz(n=1000, seed=seed, regular_url=regular_url, db_path=db_path)
    finally:
        transition_module.q_fiscal = original
    return {
        "mutation": "published CBS/IBS/IS values rounded half-up instead of half-even",
        "n_vectors": 1000,
        "n_compared": broken.get("n_compared", 0),
        "discrepancies": broken.get("discrepancies", 0),
    }


def run_diff_fuzz(
    mode: str = "offline",
    n: int = 1000,
    seed: int = 11,
    regular_url: str = "http://127.0.0.1:18080",
    db_path: Path = Path(
        "external/rfb-calculators/calculadora-rtc-regime-regular/calculadora/db/calculadora-pro.db"
    ),
) -> dict[str, Any]:
    if mode == "live":
        report = _live_rfb_diff_fuzz(n=n, seed=seed, regular_url=regular_url, db_path=db_path)
        if report.get("passed"):
            report["negative_control"] = _negative_control(seed, regular_url, db_path)
            report["passed"] = report["negative_control"]["discrepancies"] > 0
        return report
    return _offline_invariants(n=n, seed=seed)
