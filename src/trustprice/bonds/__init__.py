"""Fixed-income bond mathematics module."""

from trustprice.bonds.curve import ZeroCurve
from trustprice.bonds.daycount import DayCountConvention, year_fraction
from trustprice.bonds.pricing import (
    SPREAD_BRACKET_MAX_BPS,
    SPREAD_BRACKET_MIN_BPS,
    PriceResult,
    dv01,
    modified_duration,
    price_from_spread,
    spread_from_price,
)
from trustprice.bonds.schedule import (
    BondSpec,
    BondType,
    CashFlow,
    accrued_interest,
    generate_cash_flows,
)

__all__ = [
    "BondSpec",
    "BondType",
    "CashFlow",
    "DayCountConvention",
    "PriceResult",
    "SPREAD_BRACKET_MAX_BPS",
    "SPREAD_BRACKET_MIN_BPS",
    "ZeroCurve",
    "accrued_interest",
    "dv01",
    "generate_cash_flows",
    "modified_duration",
    "price_from_spread",
    "spread_from_price",
    "year_fraction",
]
