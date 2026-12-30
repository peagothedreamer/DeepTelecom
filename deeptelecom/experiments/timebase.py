"""Comparable integer clock ticks for time and sampling grids."""

from fractions import Fraction
from math import isfinite, ulp


def ratio(value: float) -> tuple[int, int]:
    """Recover small rational tick ratios only within four floating-point ULPs."""
    if not isfinite(value) or value <= 0:
        raise ValueError("Expected a positive, finite clock ratio")
    exact = Fraction(float(value))
    approx = exact.limit_denominator(1_000_000)
    if approx <= 0 or abs(float(approx) - value) > 4 * ulp(value):
        approx = exact
    return approx.numerator, approx.denominator
