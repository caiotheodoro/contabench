"""Core Pydantic v2 schemas, synthetic CNPJ helper, and Decimal rounding utilities."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CENT = Decimal("0.01")
RATE_Q = Decimal("0.000001")
ALIQ_PP_Q = Decimal("0.0001")


def q_brl(value: Decimal) -> Decimal:
    """Round BRL amounts half-up to exact centavos."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def q_fiscal(value: Decimal) -> Decimal:
    """Round a published CBS/IBS/IS value half-even to centavos (RFB calculadora-rtc ADR003)."""
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def q_aliq_pp(value: Decimal) -> Decimal:
    """Round a published CBS/IBS rate in percentage points half-even to 4 places (leiaute 3v2-4)."""
    return value.quantize(ALIQ_PP_Q, rounding=ROUND_HALF_EVEN)


def q_rate(value: Decimal) -> Decimal:
    """Round effective tax rates half-up to 6 decimal places."""
    return value.quantize(RATE_Q, rounding=ROUND_HALF_UP)


def generate_synthetic_cnpj(seed_int: int) -> str:
    """Generate a check-digit-valid synthetic CNPJ in the reserved 99.xxx.xxx block.

    Matches sibling repo `malha` convention: guaranteed unassigned and clean-room safe.
    """
    body = f"99{seed_int % 1_000_000:06d}0001"
    digits = [int(ch) for ch in body]
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    r1 = sum(d * w for d, w in zip(digits, w1, strict=True)) % 11
    d1 = 0 if r1 < 2 else 11 - r1
    digits.append(d1)
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    r2 = sum(d * w for d, w in zip(digits, w2, strict=True)) % 11
    d2 = 0 if r2 < 2 else 11 - r2
    digits.append(d2)
    raw = "".join(str(d) for d in digits)
    return f"{raw[:2]}.{raw[2:5]}.{raw[5:8]}/{raw[8:12]}-{raw[12:]}"


def validate_cnpj(cnpj: str) -> bool:
    """Verify Brazilian CNPJ modulo-11 check digits."""
    raw = "".join(ch for ch in cnpj if ch.isdigit())
    if len(raw) != 14 or len(set(raw)) == 1:
        return False
    digits = [int(ch) for ch in raw]
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    r1 = sum(d * w for d, w in zip(digits[:12], w1, strict=True)) % 11
    d1 = 0 if r1 < 2 else 11 - r1
    if digits[12] != d1:
        return False
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    r2 = sum(d * w for d, w in zip(digits[:13], w2, strict=True)) % 11
    d2 = 0 if r2 < 2 else 11 - r2
    return digits[13] == d2


class RuleMetadata(BaseModel):
    """Bi-temporal metadata attached to every statutory rule."""

    rule_id: str
    citation: str
    statute: str
    valid_from: date
    valid_to: date | None = None
    enacted_at: date
    status: Literal["verified", "provisional"] = "verified"
    summary: str


class ProofStep(BaseModel):
    """Single deterministic step in a Citation Proof-DAG."""

    rule_id: str
    citation: str
    formula: str
    inputs: dict[str, Any]
    output: Any


class RateSchedule(BaseModel):
    """Explicit versioned rate schedule separating statutory structure from Senate reference rates.

    Provisional post-2026 rates are never hardcoded as law; benchmark instances pass either
    the official Ministry of Finance baseline estimate or a counterfactual Senate schedule.
    """

    schedule_id: str
    label: Literal["official_baseline_est", "counterfactual_senate"]
    cbs_reference_rate: Decimal = Decimal("0.088")
    ibs_uf_reference_rate: Decimal = Decimal("0.118")
    ibs_mun_reference_rate: Decimal = Decimal("0.059")
    selective_tax_rates: dict[str, Decimal] = Field(
        default_factory=lambda: {
            "none": Decimal("0.00"),
            "sugary_beverage": Decimal("0.05"),
            "alcoholic_beverage": Decimal("0.15"),
            "tobacco": Decimal("0.35"),
            "polluting_vehicle": Decimal("0.08"),
            "mineral_extraction": Decimal("0.0025"),
        }
    )

    @property
    def ibs_total_reference_rate(self) -> Decimal:
        return self.ibs_uf_reference_rate + self.ibs_mun_reference_rate


OFFICIAL_BASELINE_SCHEDULE = RateSchedule(
    schedule_id="mf_nota_tecnica_est_26_5",
    label="official_baseline_est",
    cbs_reference_rate=Decimal("0.088"),
    ibs_uf_reference_rate=Decimal("0.118"),
    ibs_mun_reference_rate=Decimal("0.059"),
)

COUNTERFACTUAL_SENATE_HIGH = RateSchedule(
    schedule_id="cf_senate_28_0",
    label="counterfactual_senate",
    cbs_reference_rate=Decimal("0.093"),
    ibs_uf_reference_rate=Decimal("0.125"),
    ibs_mun_reference_rate=Decimal("0.062"),
)

COUNTERFACTUAL_SENATE_LOW = RateSchedule(
    schedule_id="cf_senate_24_5",
    label="counterfactual_senate",
    cbs_reference_rate=Decimal("0.082"),
    ibs_uf_reference_rate=Decimal("0.108"),
    ibs_mun_reference_rate=Decimal("0.055"),
)


# Per-tax components of `net_cash_payable_brl` in T6/T7 gold (DECISIONS.md D026). They are gold
# only: no prompt asks for them and `TARGET_FIELDS` does not score them.
TRANSITION_COMPONENT_FIELDS: tuple[str, ...] = (
    "legacy_icms_iss_brl",
    "legacy_pis_cofins_brl",
    "legacy_ipi_brl",
    "cbs_cash_brl",
    "ibs_cash_brl",
    "is_brl",
)

_CENTS_TEXT = re.compile(r"\d+\.\d{2}")


class TransitionComponents(BaseModel):
    """The six per-tax amounts paid on one T6/T7 operation, before the 2026 offset and credits.

    Parsing is strict: each value must be a string of digits with exactly two decimal places,
    as the engine writes it. A float, a negative amount, a missing or an extra field is an error.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    legacy_icms_iss_brl: Decimal
    legacy_pis_cofins_brl: Decimal
    legacy_ipi_brl: Decimal
    cbs_cash_brl: Decimal
    ibs_cash_brl: Decimal
    is_brl: Decimal

    @field_validator(*TRANSITION_COMPONENT_FIELDS, mode="before")
    @classmethod
    def _cents_text(cls, value: Any) -> Any:
        if not isinstance(value, str) or _CENTS_TEXT.fullmatch(value) is None:
            raise ValueError(f"expected a non-negative amount with two decimals as text: {value!r}")
        return value

    @classmethod
    def from_answer(cls, answer: Mapping[str, Any]) -> TransitionComponents:
        """Read the six fields from an engine answer or gold record; `KeyError` if one is absent."""
        return cls(**{key: answer[key] for key in TRANSITION_COMPONENT_FIELDS})

    @property
    def gross_brl(self) -> Decimal:
        """Sum of the six components."""
        return sum(
            (getattr(self, key) for key in TRANSITION_COMPONENT_FIELDS), start=Decimal("0.00")
        )


class TaskInstance(BaseModel):
    """Canonical frozen benchmark instance across families T1–T7 and Anchor A."""

    task_id: str
    family: Literal[
        "T1_ncm_rgi",
        "T2_fiscal_coding",
        "T3_simples_nacional",
        "T4_iss_lc116",
        "T5_nfse_audit",
        "T6_transition_calc",
        "T7_temporal_trajectories",
        "AnchorA_cfc",
    ]
    subtask: str
    split: Literal["dev", "val_cal", "test_frozen"]
    as_of: date
    cluster_id: str
    difficulty: Literal["interior", "boundary_cliff", "long_tail", "adversarial"] = "interior"
    transaction_value_brl: Decimal
    facts: dict[str, Any]
    rate_schedule: RateSchedule | None = None
    prompt_pt: str
    statute_context: list[str] = Field(default_factory=list)
    ground_truth: dict[str, Any]
    proof_dag: list[ProofStep] = Field(default_factory=list)
    signature_sha256: str = ""
    contamination_tag: Literal["synthetic_zero", "post_cutoff_real", "public_pre_cutoff"] = (
        "synthetic_zero"
    )
    is_null_flip_control: bool = False


class TemporalTrajectory(BaseModel):
    """Multi-date trajectory pairing identical facts across 5 statutory milestones."""

    trajectory_id: str
    split: Literal["dev", "val_cal", "test_frozen"]
    is_null_flip_control: bool
    dates: list[date]
    items: list[TaskInstance]


class ModelPrediction(BaseModel):
    """Structured model or floor-arm output evaluated strictly without silent repair."""

    task_id: str
    arm: str
    model_id: str
    seed: int = 0
    prompt_variant: int = 0
    parsed_ok: bool = True
    abstained: bool = False
    predicted_tax_brl: Decimal | None = None
    predicted_fields: dict[str, Any] = Field(default_factory=dict)
    cited_rule_ids: list[str] = Field(default_factory=list)
    confidence: float | None = None
    raw_text: str = ""
    prompt_sha256: str = ""


class FiscalCostProfile(BaseModel):
    """Asymmetric statutory penalty profile grounded in Lei 9.430/1996 art. 44."""

    name: str
    citation: str
    c_under: Decimal
    c_over: Decimal
    c_fixed: Decimal = Decimal("0.00")

    @property
    def gamma(self) -> Decimal:
        return self.c_under / self.c_over

    @property
    def newsvendor_quantile(self) -> Decimal:
        return self.c_under / (self.c_under + self.c_over)
