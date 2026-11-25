"""Differential fuzzer against RFB MIT `calculadora-rtc-*` APIs (live) & statutory invariants (offline)."""

from __future__ import annotations

import json
import random
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import evaluate_simples
from contabench.rules.transition import evaluate_transition
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE, q_brl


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


def _live_rfb_diff_fuzz(
    n: int,
    seed: int,
    regular_url: str,
) -> dict[str, Any]:
    """Differential-fuzz contabench against local RFB `calculadora-rtc-regime-regular` REST API."""
    rng = random.Random(seed)
    discrepancies: list[dict[str, Any]] = []
    tested = 0

    for i in range(n):
        v_net = q_brl(Decimal(rng.randint(100, 100_000)))
        payload = {
            "id": f"cb-fuzz-{i}",
            "versao": "1.0",
            "dataHoraEmissao": "2026-06-15T12:00:00-03:00",
            "municipio": 3550308,
            "uf": "SP",
            "itens": [
                {
                    "numero": 1,
                    "ncm": "84713012",
                    "cst": "000",
                    "baseCalculo": float(v_net),
                    "quantidade": 1,
                    "unidade": "UN",
                    "cClassTrib": "000001",
                }
            ],
        }
        req = Request(
            f"{regular_url.rstrip('/')}/api/calculadora/regime-geral",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=5) as resp:
                rfb_out = json.loads(resp.read().decode("utf-8"))
        except URLError as exc:
            return {
                "mode": "live_rfb",
                "n_vectors": tested,
                "passed": False,
                "error": f"RFB calculator endpoint unreachable at {regular_url}: {exc}",
            }
        tested += 1
        ours, _ = evaluate_transition(
            {
                "operation_kind": "goods",
                "net_price_ex_tax_brl": str(v_net),
                "regime": "lucro_real",
                "legacy_icms_or_iss_rate": "0.00",
                "lc214_reduction_pct": "0.00",
                "accessory_obligations_met": True,
            },
            as_of=date(2026, 6, 15),
            rate_schedule=OFFICIAL_BASELINE_SCHEDULE,
        )
        # Extract CBS highlighted from RFB response structure
        rfb_cbs = Decimal(
            str(rfb_out.get("total", {}).get("tribCalc", {}).get("CBS", {}).get("vCBS", "0.00"))
        )
        if abs(rfb_cbs - Decimal(ours["cbs_highlighted_brl"])) > Decimal("0.01"):
            discrepancies.append(
                {
                    "vec": i,
                    "v_net": str(v_net),
                    "rfb_cbs": str(rfb_cbs),
                    "ours": ours["cbs_highlighted_brl"],
                }
            )

    return {
        "mode": "live_rfb",
        "regular_url": regular_url,
        "n_vectors": tested,
        "seed": seed,
        "discrepancies": len(discrepancies),
        "sample_failures": discrepancies[:5],
        "passed": len(discrepancies) == 0,
    }


def run_diff_fuzz(
    mode: str = "offline",
    n: int = 1000,
    seed: int = 11,
    regular_url: str = "http://localhost:8080",
) -> dict[str, Any]:
    if mode == "live":
        return _live_rfb_diff_fuzz(n=n, seed=seed, regular_url=regular_url)
    return _offline_invariants(n=n, seed=seed)
