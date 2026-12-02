"""Exact one-sided binomial bounds on a gold error rate found by review of a random sample.

The review pack asks: of the items sampled at random, how many carry a wrong gold answer, and
what does that say about the items that were not sampled? A point estimate (errors / items) does
not answer the second part: zero errors in 20 items and zero errors in 2,000 items are both 0%.
This module computes the Clopper-Pearson bound, the largest error rate that would still produce
so few errors with probability above `1 - confidence`.

Everything is integer arithmetic. A rate is searched on a grid of `1 / GRID` and an upper bound
is rounded up to the grid, a lower bound down, so a reported bound is never tighter than the
exact one. No float enters a result.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from math import comb
from typing import Any

GRID = 1_000_000
BOUND_Q = Decimal("0.000001")
DEFAULT_CONFIDENCE = Decimal("0.95")
MAX_SAMPLE_SEARCH = 1_000_000


class BoundInputError(ValueError):
    """An error count, sample size, confidence or target that has no bound."""


def _alpha(confidence: Decimal) -> Fraction:
    if not isinstance(confidence, Decimal) or not confidence.is_finite():
        raise BoundInputError("confidence must be a finite Decimal, for example Decimal('0.95')")
    if not Decimal("0") < confidence < Decimal("1"):
        raise BoundInputError(f"confidence must be strictly between 0 and 1: {confidence}")
    return 1 - Fraction(confidence)


def _check_rate(name: str, value: Any) -> None:
    """A target or a bound is a Decimal in (0, 1]. A float is refused: `0.02` as a float is not 0.02."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise BoundInputError(
            f"{name} must be a finite Decimal, for example Decimal('0.02'): {value!r}"
        )
    if not Decimal("0") < value <= Decimal("1"):
        raise BoundInputError(f"{name} must be in (0, 1]: {value!r}")


def _check_counts(errors: int, n: int) -> None:
    for name, value in (("errors", errors), ("n", n)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise BoundInputError(f"{name} must be an int: {value!r}")
    if n < 1:
        raise BoundInputError("n must be at least 1: nothing was reviewed, so nothing is bounded")
    if not 0 <= errors <= n:
        raise BoundInputError(f"errors must be between 0 and n: {errors} of {n}")


def _cdf_at_most(errors: int, n: int, u: int) -> Fraction:
    """P(X <= errors) for X ~ Binomial(n, u / GRID), exact."""
    v = GRID - u
    total = sum(comb(n, i) * u**i * v ** (n - i) for i in range(errors + 1))
    return Fraction(total, GRID**n)


def _to_decimal(u: int) -> Decimal:
    return (Decimal(u) / Decimal(GRID)).quantize(BOUND_Q)


def upper_bound(errors: int, n: int, confidence: Decimal = DEFAULT_CONFIDENCE) -> Decimal:
    """One-sided Clopper-Pearson upper bound on the error rate, rounded up to six places.

    The smallest grid rate `p` with `P(X <= errors | n, p) <= 1 - confidence`. With `errors == n`
    the bound is 1.
    """
    _check_counts(errors, n)
    alpha = _alpha(confidence)
    if errors == n:
        return _to_decimal(GRID)
    low, high = 0, GRID  # cdf(low) = 1 > alpha; cdf(high) = 0 <= alpha
    while high - low > 1:
        mid = (low + high) // 2
        if _cdf_at_most(errors, n, mid) <= alpha:
            high = mid
        else:
            low = mid
    return _to_decimal(high)


def lower_bound(errors: int, n: int, confidence: Decimal = DEFAULT_CONFIDENCE) -> Decimal:
    """One-sided Clopper-Pearson lower bound on the error rate, rounded down to six places."""
    _check_counts(errors, n)
    alpha = _alpha(confidence)
    if errors == 0:
        return _to_decimal(0)
    low, high = 0, GRID  # P(X >= errors) is 0 at low, 1 at high

    def tail(u: int) -> Fraction:
        return 1 - _cdf_at_most(errors - 1, n, u)

    while high - low > 1:
        mid = (low + high) // 2
        if tail(mid) <= alpha:
            low = mid
        else:
            high = mid
    return _to_decimal(low)


def mixture_bound_is_conservative(errors: int, n: int, bound: Decimal) -> bool:
    """Whether the binomial bound may be read as a bound on a mean rate over unequal strata.

    A pooled sample drawn from several families is a sum of Bernoulli trials whose error
    probabilities differ. Hoeffding (1956, "On the distribution of the number of successes in
    independent trials") shows that such a sum has `P(S <= c)` no larger than the binomial with
    the mean probability whenever `c <= n * p - 1`. At the bound that is `errors <= n * bound - 1`;
    when it holds the binomial bound is not too tight for the mean rate of the mixture.
    """
    _check_counts(errors, n)
    _check_rate("bound", bound)
    return Fraction(errors) <= n * Fraction(bound) - 1


def min_sample_size(
    target: Decimal, errors: int = 0, confidence: Decimal = DEFAULT_CONFIDENCE
) -> int | None:
    """Smallest `n` whose upper bound with `errors` errors is strictly below `target`."""
    _check_rate("target", target)
    if isinstance(errors, bool) or not isinstance(errors, int) or errors < 0:
        raise BoundInputError(f"errors must be a non-negative int: {errors!r}")

    def ok(n: int) -> bool:
        return upper_bound(errors, n, confidence) < target

    low = max(errors, 1)
    if ok(low):
        return low
    high = low
    while not ok(high):
        low, high = high, high * 2
        if high > MAX_SAMPLE_SEARCH:
            return None
    while high - low > 1:  # the bound falls as n grows with the error count fixed
        mid = (low + high) // 2
        if ok(mid):
            high = mid
        else:
            low = mid
    return high


def max_errors_allowed(
    n: int, target: Decimal, confidence: Decimal = DEFAULT_CONFIDENCE
) -> int | None:
    """Largest error count whose upper bound is strictly below `target`; `None` if not even zero."""
    _check_counts(0, n)
    _check_rate("target", target)
    allowed: int | None = None
    for errors in range(n + 1):
        if upper_bound(errors, n, confidence) < target:
            allowed = errors
        else:
            break
    return allowed


def _hypergeom_cdf_at_most(errors: int, n: int, population: int, wrong: int) -> Fraction:
    """P(X <= errors) when `n` of `population` items are drawn without replacement, `wrong` bad."""
    total = sum(
        comb(wrong, i) * comb(population - wrong, n - i) for i in range(min(errors, wrong) + 1)
    )
    return Fraction(total, comb(population, n))


def finite_population_upper_errors(
    errors: int, n: int, population: int, confidence: Decimal = DEFAULT_CONFIDENCE
) -> int:
    """Largest count of wrong items in a finite population not excluded by a simple random sample.

    The largest `K` with `P(X <= errors | population, K, n) > 1 - confidence`, `X` hypergeometric.
    It is the exact one-sided bound for a simple random sample drawn without replacement. The
    review pack's random part is stratified by family, so for the pack this is a sensitivity
    reading beside the registered binomial bound and never replaces it.
    """
    _check_counts(errors, n)
    alpha = _alpha(confidence)
    if isinstance(population, bool) or not isinstance(population, int) or population < n:
        raise BoundInputError(f"population must be an int of at least n: {population!r}")
    low, high = errors, population - (n - errors) + 1  # cdf(low) = 1 > alpha; cdf(high) = 0
    while high - low > 1:
        mid = (low + high) // 2
        if _hypergeom_cdf_at_most(errors, n, population, mid) > alpha:
            low = mid
        else:
            high = mid
    return low


def finite_population_report(
    errors: int, n: int, population: int, confidence: Decimal = DEFAULT_CONFIDENCE
) -> dict[str, Any]:
    """The finite-population reading as text, with the binomial bound it is compared with."""
    wrong = finite_population_upper_errors(errors, n, population, confidence)
    share_up = -((-wrong * GRID) // population)  # ceiling, in grid units
    binomial = upper_bound(errors, n, confidence)
    return {
        "n": n,
        "errors": errors,
        "population": population,
        "upper_wrong_items_in_population": wrong,
        "upper_share_of_population": str(_to_decimal(share_up)),
        "binomial_upper_bound": str(binomial),
        "binomial_is_not_tighter": _to_decimal(share_up) <= binomial,
        "method": "hypergeometric_one_sided_exact_simple_random_sample",
    }


def bound_report(errors: int, n: int, confidence: Decimal = DEFAULT_CONFIDENCE) -> dict[str, Any]:
    """Counts, point estimate and both one-sided bounds as text, ready for a JSON artifact."""
    upper = upper_bound(errors, n, confidence)
    point = (Decimal(errors) / Decimal(n)).quantize(BOUND_Q)
    return {
        "n": n,
        "errors": errors,
        "confidence_one_sided": str(confidence),
        "point_estimate": str(point),
        "upper_bound": str(upper),
        "lower_bound": str(lower_bound(errors, n, confidence)),
        "mixture_reading_conservative": mixture_bound_is_conservative(errors, n, upper),
        "method": "clopper_pearson_one_sided_exact_integer_grid_1e-6",
    }


def design_table(
    sample_sizes: dict[str, int],
    targets: tuple[Decimal, ...],
    confidence: Decimal = DEFAULT_CONFIDENCE,
    max_errors_listed: int = 3,
) -> dict[str, Any]:
    """What each sample size can show before any answer exists.

    Per named sample: the upper bound at 0..`max_errors_listed` errors and, per target, the
    largest error count that still keeps the bound below it. Per target: the smallest sample
    that reaches it with zero errors and with one.
    """
    by_sample: dict[str, Any] = {}
    for name in sorted(sample_sizes):
        n = sample_sizes[name]
        by_sample[name] = {
            "n": n,
            "upper_bound_by_errors": {
                str(k): str(upper_bound(k, n, confidence))
                for k in range(min(max_errors_listed, n) + 1)
            },
            "max_errors_below_target": {
                str(t): max_errors_allowed(n, t, confidence) for t in targets
            },
        }
    return {
        "confidence_one_sided": str(confidence),
        "samples": by_sample,
        "min_sample_size_for_target": {
            str(t): {
                "zero_errors": min_sample_size(t, 0, confidence),
                "one_error": min_sample_size(t, 1, confidence),
            }
            for t in targets
        },
    }
