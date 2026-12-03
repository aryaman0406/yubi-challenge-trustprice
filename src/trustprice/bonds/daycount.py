"""Day-count conventions for fixed-income accrual and discounting."""

from __future__ import annotations

import calendar
from datetime import date
from enum import Enum


class DayCountConvention(str, Enum):
    """Supported day-count conventions."""

    ACT_365F = "ACT/365F"
    THIRTY_360 = "30/360"
    ACT_ACT_ISDA = "ACT/ACT_ISDA"


def _act_act_isda(start: date, end: date) -> float:
    """Compute ACT/ACT ISDA year fraction across calendar-year boundaries.

    Each calendar year is divided by 365 (non-leap) or 366 (leap).
    Note: ACT/ACT ISDA differs from ACT/ACT ICMA (which uses coupon-period lengths).
    """
    if start == end:
        return 0.0

    total = 0.0
    for year in range(start.year, end.year + 1):
        year_start = date(year, 1, 1)
        next_year_start = date(year + 1, 1, 1)
        seg_start = max(start, year_start)
        seg_end = min(end, next_year_start)
        if seg_end > seg_start:
            days_in_year = 366.0 if calendar.isleap(year) else 365.0
            total += (seg_end - seg_start).days / days_in_year
    return total


def _thirty_360_isda(start: date, end: date) -> float:
    """Compute 30/360 ISDA Bond Basis year fraction (no February adjustment)."""
    d1 = min(start.day, 30)
    d2 = 30 if (end.day == 31 and d1 == 30) else end.day
    days = 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)
    return days / 360.0


def year_fraction(start: date, end: date, convention: DayCountConvention) -> float:
    """Compute the year fraction between two dates under the given convention.

    Raises ValueError if end < start or convention is unsupported.
    """
    if end < start:
        raise ValueError(f"end date ({end}) must not be before start date ({start})")
    if start == end:
        return 0.0

    if convention == DayCountConvention.ACT_365F:
        return (end - start).days / 365.0
    if convention == DayCountConvention.THIRTY_360:
        return _thirty_360_isda(start, end)
    if convention == DayCountConvention.ACT_ACT_ISDA:
        return _act_act_isda(start, end)
    raise ValueError(f"Unsupported day count convention: {convention}")
