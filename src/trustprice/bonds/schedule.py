"""Bond specifications, coupon schedules, cash flows, and accrued interest."""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date
from enum import Enum

from trustprice.bonds.daycount import DayCountConvention, year_fraction


class BondType(str, Enum):
    """Supported fixed-income bond structures."""

    FIXED = "fixed"
    ZERO = "zero"
    AMORTISING = "amortising"


@dataclass(frozen=True)
class CashFlow:
    """Single scheduled bond cash flow."""

    period_start: date
    pay_date: date
    outstanding_principal: float
    coupon_amount: float
    principal_amount: float

    @property
    def total_amount(self) -> float:
        return self.coupon_amount + self.principal_amount


@dataclass(frozen=True)
class BondSpec:
    """Immutable specification of a fixed-income bond."""

    bond_id: str
    bond_type: BondType
    issue_date: date
    maturity_date: date
    coupon_rate: float
    frequency: int
    day_count: DayCountConvention
    face_value: float = 100.0
    amortisation_schedule: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        if not self.bond_id or not self.bond_id.strip():
            raise ValueError("bond_id must be a non-empty string")
        if self.maturity_date <= self.issue_date:
            raise ValueError(
                f"maturity_date ({self.maturity_date}) must be after issue_date ({self.issue_date})"
            )
        if not math.isfinite(self.face_value) or self.face_value <= 0.0:
            raise ValueError(f"face_value must be finite and positive, got {self.face_value}")
        if not math.isfinite(self.coupon_rate) or self.coupon_rate < 0.0:
            raise ValueError(f"coupon_rate must be finite and non-negative, got {self.coupon_rate}")

        if self.bond_type == BondType.ZERO:
            if self.frequency != 0:
                raise ValueError(f"Zero-coupon bond must have frequency=0, got {self.frequency}")
            if self.coupon_rate != 0.0:
                raise ValueError(f"Zero-coupon bond must have coupon_rate=0.0, got {self.coupon_rate}")
            if self.amortisation_schedule is not None:
                raise ValueError("Zero-coupon bond cannot have an amortisation_schedule")
        else:
            if self.frequency not in (1, 2, 4, 12):
                raise ValueError(
                    f"Coupon-bearing bond frequency must be one of (1, 2, 4, 12), got {self.frequency}"
                )

        if self.amortisation_schedule is not None:
            if self.bond_type != BondType.AMORTISING:
                raise ValueError("amortisation_schedule is only valid for AMORTISING bonds")
            for idx, amt in enumerate(self.amortisation_schedule):
                if not math.isfinite(amt) or amt < 0.0:
                    raise ValueError(
                        f"amortisation_schedule[{idx}] must be finite and non-negative, got {amt}"
                    )
            expected_periods = len(_generate_payment_dates(self.issue_date, self.maturity_date, self.frequency))
            if len(self.amortisation_schedule) != expected_periods:
                raise ValueError(
                    f"amortisation_schedule length ({len(self.amortisation_schedule)}) "
                    f"must match number of coupon dates ({expected_periods})"
                )
            total_repaid = sum(self.amortisation_schedule)
            if abs(total_repaid - self.face_value) > 1e-9:
                raise ValueError(
                    f"amortisation_schedule must repay face_value ({self.face_value}) exactly, "
                    f"got {total_repaid}"
                )


def _subtract_months(anchor: date, months: int) -> date:
    """Subtract months from an anchor date, clamping to month-end without drifting."""
    total_months = anchor.year * 12 + (anchor.month - 1) - months
    year = total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def _generate_payment_dates(issue_date: date, maturity_date: date, frequency: int) -> list[date]:
    """Generate unadjusted coupon payment dates backward from maturity_date."""
    if frequency == 0:
        return [maturity_date]

    months_per_period = 12 // frequency
    dates_desc: list[date] = []
    k = 0
    while True:
        dt = _subtract_months(maturity_date, k * months_per_period)
        if dt <= issue_date:
            break
        dates_desc.append(dt)
        k += 1
    dates_desc.reverse()
    return dates_desc


def validate_settlement_date(bond: BondSpec, settlement_date: date) -> None:
    """Validate that issue_date <= settlement_date < maturity_date."""
    if settlement_date < bond.issue_date:
        raise ValueError(
            f"settlement_date ({settlement_date}) cannot be before issue_date ({bond.issue_date})"
        )
    if settlement_date >= bond.maturity_date:
        raise ValueError(
            f"settlement_date ({settlement_date}) must be before maturity_date ({bond.maturity_date})"
        )


def generate_cash_flows(bond: BondSpec) -> list[CashFlow]:
    """Generate the full schedule of bond cash flows from issue to maturity."""
    if bond.bond_type == BondType.ZERO:
        return [
            CashFlow(
                period_start=bond.issue_date,
                pay_date=bond.maturity_date,
                outstanding_principal=bond.face_value,
                coupon_amount=0.0,
                principal_amount=bond.face_value,
            )
        ]

    pay_dates = _generate_payment_dates(bond.issue_date, bond.maturity_date, bond.frequency)
    n_periods = len(pay_dates)

    if bond.bond_type == BondType.FIXED:
        principals = [0.0] * (n_periods - 1) + [bond.face_value]
    elif bond.amortisation_schedule is not None:
        principals = list(bond.amortisation_schedule)
    else:
        step_principal = bond.face_value / n_periods
        principals = [step_principal] * (n_periods - 1)
        principals.append(bond.face_value - sum(principals))

    cash_flows: list[CashFlow] = []
    outstanding = bond.face_value
    prev_date = bond.issue_date

    for pay_date, principal_amt in zip(pay_dates, principals):
        yf = year_fraction(prev_date, pay_date, bond.day_count)
        coupon_amt = outstanding * bond.coupon_rate * yf
        cash_flows.append(
            CashFlow(
                period_start=prev_date,
                pay_date=pay_date,
                outstanding_principal=outstanding,
                coupon_amount=coupon_amt,
                principal_amount=principal_amt,
            )
        )
        outstanding -= principal_amt
        prev_date = pay_date

    return cash_flows


def accrued_interest(bond: BondSpec, settlement_date: date) -> float:
    """Compute accrued interest as of settlement_date using the bond's day count."""
    validate_settlement_date(bond, settlement_date)

    if bond.bond_type == BondType.ZERO or settlement_date == bond.issue_date:
        return 0.0

    for cf in generate_cash_flows(bond):
        if settlement_date == cf.pay_date:
            return 0.0
        if cf.period_start < settlement_date < cf.pay_date:
            yf = year_fraction(cf.period_start, settlement_date, bond.day_count)
            return cf.outstanding_principal * bond.coupon_rate * yf

    return 0.0
