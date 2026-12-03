"""Government zero-coupon yield curve with linear interpolation and flat extrapolation."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ZeroCurve:
    """Continuous-compounded government zero curve."""

    tenors_years: tuple[float, ...]
    zero_rates: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.tenors_years) == 0:
            raise ValueError("ZeroCurve must contain at least one tenor point")
        if len(self.tenors_years) != len(self.zero_rates):
            raise ValueError("tenors_years and zero_rates must have the same length")

        prev_t = -math.inf
        for t, r in zip(self.tenors_years, self.zero_rates):
            if not math.isfinite(t) or not math.isfinite(r):
                raise ValueError("ZeroCurve tenors and rates must be finite numbers")
            if t < 0.0:
                raise ValueError(f"ZeroCurve tenor must be non-negative, got {t}")
            if t <= prev_t:
                raise ValueError("ZeroCurve tenors must be strictly increasing")
            prev_t = t

    def zero_rate(self, tenor_years: float) -> float:
        """Interpolate continuous zero rate at tenor_years (flat extrapolation outside domain)."""
        if not math.isfinite(tenor_years):
            raise ValueError(f"tenor_years must be finite, got {tenor_years}")
        if tenor_years < 0.0:
            raise ValueError(f"tenor_years must be non-negative, got {tenor_years}")

        tenors = self.tenors_years
        rates = self.zero_rates

        if tenor_years <= tenors[0]:
            return rates[0]
        if tenor_years >= tenors[-1]:
            return rates[-1]

        for idx in range(1, len(tenors)):
            t_hi = tenors[idx]
            if tenor_years <= t_hi:
                t_lo = tenors[idx - 1]
                r_lo = rates[idx - 1]
                r_hi = rates[idx]
                weight = (tenor_years - t_lo) / (t_hi - t_lo)
                return r_lo + weight * (r_hi - r_lo)

        return rates[-1]
