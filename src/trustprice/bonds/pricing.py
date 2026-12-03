"""Bond pricing, spread solving, modified duration, and DV01."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from scipy.optimize import brentq

from trustprice.bonds.curve import ZeroCurve
from trustprice.bonds.schedule import (
    BondSpec,
    accrued_interest,
    generate_cash_flows,
    validate_settlement_date,
)

# Bracket for spread root-finding in basis points: [-10%, +200%] continuously compounded spread.
SPREAD_BRACKET_MIN_BPS = -1000.0
SPREAD_BRACKET_MAX_BPS = 20000.0


@dataclass(frozen=True)
class PriceResult:
    """Result of pricing a bond from a zero curve and spread."""

    dirty_price: float
    clean_price: float
    accrued_interest: float


def _remaining_cash_flows_with_tenors(
    bond: BondSpec,
    settlement_date: date,
) -> list[tuple[float, float]]:
    """Return (tenor_act365f, total_cash_flow) for all cash flows strictly after settlement_date."""
    validate_settlement_date(bond, settlement_date)
    items: list[tuple[float, float]] = []
    for cf in generate_cash_flows(bond):
        if cf.pay_date > settlement_date:
            t_years = (cf.pay_date - settlement_date).days / 365.0
            items.append((t_years, cf.total_amount))
    return items


def price_from_spread(
    bond: BondSpec,
    curve: ZeroCurve,
    settlement_date: date,
    spread_bps: float,
) -> PriceResult:
    """Price a bond using continuous compounding on ACT/365F discount tenors."""
    if not math.isfinite(spread_bps):
        raise ValueError(f"spread_bps must be finite, got {spread_bps}")

    spread = spread_bps / 10000.0
    flows = _remaining_cash_flows_with_tenors(bond, settlement_date)

    dirty = 0.0
    for t_years, amount in flows:
        r = curve.zero_rate(t_years)
        dirty += amount * math.exp(-(r + spread) * t_years)

    accrued = accrued_interest(bond, settlement_date)
    clean = dirty - accrued
    return PriceResult(dirty_price=dirty, clean_price=clean, accrued_interest=accrued)


def spread_from_price(
    bond: BondSpec,
    curve: ZeroCurve,
    settlement_date: date,
    clean_price: float,
    min_spread_bps: float = SPREAD_BRACKET_MIN_BPS,
    max_spread_bps: float = SPREAD_BRACKET_MAX_BPS,
) -> float:
    """Solve for the continuous spread (bps) matching clean_price via Brent's method."""
    if not math.isfinite(clean_price):
        raise ValueError(f"clean_price must be finite, got {clean_price}")
    if not math.isfinite(min_spread_bps) or not math.isfinite(max_spread_bps):
        raise ValueError("Spread bracket bounds must be finite")
    if min_spread_bps >= max_spread_bps:
        raise ValueError("min_spread_bps must be strictly less than max_spread_bps")

    accrued = accrued_interest(bond, settlement_date)
    target_dirty = clean_price + accrued
    if target_dirty <= 0.0:
        raise ValueError(
            f"Target dirty price ({target_dirty}) must be positive; unreachable for any finite spread"
        )

    flows = _remaining_cash_flows_with_tenors(bond, settlement_date)
    zero_rates = [curve.zero_rate(t) for t, _ in flows]

    def objective(s_bps: float) -> float:
        s = s_bps / 10000.0
        pv = sum(
            amt * math.exp(-(r + s) * t)
            for (t, amt), r in zip(flows, zero_rates)
        )
        return pv - target_dirty

    f_lo = objective(min_spread_bps)
    f_hi = objective(max_spread_bps)
    if f_lo < 0.0:
        raise ValueError(
            f"clean_price ({clean_price}) exceeds maximum price at min_spread_bps ({min_spread_bps} bps)"
        )
    if f_hi > 0.0:
        raise ValueError(
            f"clean_price ({clean_price}) is below minimum price at max_spread_bps ({max_spread_bps} bps)"
        )

    return float(brentq(objective, min_spread_bps, max_spread_bps, xtol=1e-12, rtol=1e-12, maxiter=200))


def modified_duration(
    bond: BondSpec,
    curve: ZeroCurve,
    settlement_date: date,
    spread_bps: float,
) -> float:
    """Compute analytical modified duration: -(1 / dirty_price) * dP/ds."""
    if not math.isfinite(spread_bps):
        raise ValueError(f"spread_bps must be finite, got {spread_bps}")

    spread = spread_bps / 10000.0
    flows = _remaining_cash_flows_with_tenors(bond, settlement_date)

    dirty = 0.0
    weighted_pv = 0.0
    for t_years, amount in flows:
        r = curve.zero_rate(t_years)
        pv = amount * math.exp(-(r + spread) * t_years)
        dirty += pv
        weighted_pv += t_years * pv

    return weighted_pv / dirty


def dv01(
    bond: BondSpec,
    curve: ZeroCurve,
    settlement_date: date,
    spread_bps: float,
) -> float:
    """Compute DV01: positive price change per 1 bp shift per 100 of original face value."""
    if not math.isfinite(spread_bps):
        raise ValueError(f"spread_bps must be finite, got {spread_bps}")

    spread = spread_bps / 10000.0
    flows = _remaining_cash_flows_with_tenors(bond, settlement_date)

    weighted_pv = 0.0
    for t_years, amount in flows:
        r = curve.zero_rate(t_years)
        pv = amount * math.exp(-(r + spread) * t_years)
        weighted_pv += t_years * pv

    return weighted_pv * 1e-4 * (100.0 / bond.face_value)
