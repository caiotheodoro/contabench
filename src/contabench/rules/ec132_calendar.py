"""The EC 132/2023 transition calendar, read from one place by every family.

ADCT arts. 125 to 129 fix what each tax charges in each year of 2026 to 2033. A family that needs
one of those rates calls a function here instead of holding its own copy, so two families cannot
disagree about the same rule on the same date (`tests/test_rate_consistency.py`, `DECISIONS.md`
D026).

The numbers stay in `rules/transition.py`, which the live comparison with the RFB calculator is
bound to; this module only forwards to it. What is statute and what is not:

- ICMS/ISS proportion: ADCT art. 128 (9/10 to 6/10 in 2029 to 2032) and art. 129 (extinct from
  2033). The test parses both from `data/statutes/corpus.json`.
- CBS and IBS in 2026 to 2028: ADCT arts. 125 and 127. Parsed the same way.
- IBS in 2029 to 2032 as 0.10 to 0.40 of the reference rate: no excerpt in the corpus says this.
  It is a benchmark convention, the same in every family, and nothing more is claimed for it.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from contabench.rules.transition import _legacy_step_factor, reform_nominal_rates_pp
from contabench.schema import RateSchedule


def legacy_icms_iss_factor(as_of: date) -> Decimal:
    """Proportion of the legislated ICMS or ISS rate charged on `as_of` (ADCT arts. 128 and 129)."""
    return _legacy_step_factor(as_of.year)


def reform_vat_rate(as_of: date, schedule: RateSchedule) -> Decimal:
    """Nominal CBS + IBS rate on `as_of`, as a fraction, before any LC 214 reduction."""
    nominal = reform_nominal_rates_pp(as_of.year, schedule)
    return (nominal["cbs"] + nominal["ibs_uf"] + nominal["ibs_mun"]) / Decimal("100")
