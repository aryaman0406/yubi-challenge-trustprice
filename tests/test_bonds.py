"""Unit, hand-worked, invariant, and edge-case tests for src/trustprice/bonds."""

from __future__ import annotations

import math
from datetime import date

import pytest

from trustprice.bonds import (
    BondSpec,
    BondType,
    DayCountConvention,
    SPREAD_BRACKET_MAX_BPS,
    SPREAD_BRACKET_MIN_BPS,
    ZeroCurve,
    accrued_interest,
    dv01,
    generate_cash_flows,
    modified_duration,
    price_from_spread,
    spread_from_price,
    year_fraction,
)


def test_hand_worked_zero_coupon_bond() -> None:
    """Hand-worked zero-coupon bond priced with continuous compounding.

    Issue: 2025-01-01, Maturity: 2027-01-01 (730 days -> t = 730 / 365 = 2.0)
    Settlement: 2025-01-01, Face: 100.0
    Flat curve: 4.0% (0.04), Spread: 150 bps (0.015) -> total rate = 0.055
    Dirty = Clean = 100 * exp(-0.055 * 2.0) = 100 * exp(-0.11)
    ModDur = t = 2.0
    DV01 = 2.0 * (100 * exp(-0.11)) * 1e-4
    """
    bond = BondSpec(
        bond_id="ZERO-1",
        bond_type=BondType.ZERO,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
        coupon_rate=0.0,
        frequency=0,
        day_count=DayCountConvention.ACT_365F,
        face_value=100.0,
    )
    curve = ZeroCurve(tenors_years=(1.0, 5.0), zero_rates=(0.04, 0.04))
    res = price_from_spread(bond, curve, date(2025, 1, 1), spread_bps=150.0)

    expected_price = 100.0 * math.exp(-0.11)
    assert res.accrued_interest == 0.0
    assert res.dirty_price == pytest.approx(expected_price, abs=1e-12)
    assert res.clean_price == pytest.approx(expected_price, abs=1e-12)
    assert modified_duration(bond, curve, date(2025, 1, 1), 150.0) == pytest.approx(2.0, abs=1e-12)
    assert dv01(bond, curve, date(2025, 1, 1), 150.0) == pytest.approx(
        2.0 * expected_price * 1e-4, abs=1e-12
    )


def test_hand_worked_fixed_coupon_mid_period() -> None:
    """Hand-worked fixed-coupon annual bond with 30/360 ISDA accrual and ACT/365F discounting.

    Issue: 2025-01-15, Maturity: 2027-01-15, Annual, 6% coupon, Face: 100.0, 30/360.
    Coupon dates: 2026-01-15 (6.0), 2027-01-15 (106.0).
    Settlement: 2026-07-15 (in final period; 2026-01-15 flow is excluded).
    Accrued (30/360 ISDA, 2026-01-15 to 2026-07-15):
      (360*0 + 30*6 + 0) / 360 = 0.5 yr -> 100 * 0.06 * 0.5 = 3.0.
    Days from 2026-07-15 to 2027-01-15:
      16 (Jul) + 31 (Aug) + 30 (Sep) + 31 (Oct) + 30 (Nov) + 31 (Dec) + 15 (Jan) = 184 days.
    Discount tenor t = 184 / 365.
    Flat curve: 5.0% (0.05), Spread: 100 bps (0.01) -> total rate = 0.06.
    Dirty = 106.0 * exp(-0.06 * 184 / 365).
    Clean = Dirty - 3.0.
    """
    bond = BondSpec(
        bond_id="FIX-1",
        bond_type=BondType.FIXED,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2027, 1, 15),
        coupon_rate=0.06,
        frequency=1,
        day_count=DayCountConvention.THIRTY_360,
        face_value=100.0,
    )
    curve = ZeroCurve(tenors_years=(0.5, 2.0), zero_rates=(0.05, 0.05))
    settle = date(2026, 7, 15)
    res = price_from_spread(bond, curve, settle, spread_bps=100.0)

    expected_accrued = 3.0
    expected_t = 184.0 / 365.0
    expected_dirty = 106.0 * math.exp(-0.06 * expected_t)
    expected_clean = expected_dirty - expected_accrued

    assert res.accrued_interest == pytest.approx(expected_accrued, abs=1e-12)
    assert res.dirty_price == pytest.approx(expected_dirty, abs=1e-12)
    assert res.clean_price == pytest.approx(expected_clean, abs=1e-12)


def test_hand_worked_amortising_bond() -> None:
    """Hand-worked multi-period equal-principal amortising bond.

    Issue: 2025-01-01, Maturity: 2026-01-01, Semi-annual, 8% coupon, Face: 1000.0, ACT/365F.
    Payment dates backward from 2026-01-01:
      Period 1: 2025-01-01 to 2025-07-01 = 181 days; outstanding = 1000.0; principal = 500.0
      Period 2: 2025-07-01 to 2026-01-01 = 184 days; outstanding =  500.0; principal = 500.0
    Cash flows:
      CF1 = 500 + 1000 * 0.08 * (181 / 365) = 500 + 39.67123287671233 = 539.6712328767123
      CF2 = 500 +  500 * 0.08 * (184 / 365) = 500 + 20.16438356164384 = 520.1643835616438
    Settlement: 2025-01-01, Flat curve: 3.0% (0.03), Spread: 200 bps (0.02) -> total rate = 0.05.
    Discount tenors & factors (ACT/365F):
      t1 = 181 / 365 = 0.4958904109589041 -> DF1 = exp(-0.05 * 181 / 365) = 0.9755101134650934
      t2 = 365 / 365 = 1.0                -> DF2 = exp(-0.05 * 1.0)       = 0.9512294245007140
    Dirty = Clean = CF1 * DF1 + CF2 * DF2.
    """
    bond = BondSpec(
        bond_id="AMORT-1",
        bond_type=BondType.AMORTISING,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2026, 1, 1),
        coupon_rate=0.08,
        frequency=2,
        day_count=DayCountConvention.ACT_365F,
        face_value=1000.0,
    )
    curve = ZeroCurve(tenors_years=(1.0,), zero_rates=(0.03,))
    res = price_from_spread(bond, curve, date(2025, 1, 1), spread_bps=200.0)

    cf1 = 500.0 + 1000.0 * 0.08 * (181.0 / 365.0)
    cf2 = 500.0 + 500.0 * 0.08 * (184.0 / 365.0)
    expected_dirty = cf1 * math.exp(-0.05 * (181.0 / 365.0)) + cf2 * math.exp(-0.05 * 1.0)

    assert res.accrued_interest == 0.0
    assert res.dirty_price == pytest.approx(expected_dirty, abs=1e-12)


def test_thirty_360_isda_day31_and_february() -> None:
    """Verify 30/360 ISDA Bond Basis rules (no February adjustment)."""
    # d1=31 -> D1=30; d2=31 -> D2=30
    assert year_fraction(date(2025, 1, 31), date(2025, 3, 31), DayCountConvention.THIRTY_360) == pytest.approx(
        60.0 / 360.0
    )
    # d1=30 -> D1=30; d2=31 -> D2=30
    assert year_fraction(date(2025, 1, 30), date(2025, 3, 31), DayCountConvention.THIRTY_360) == pytest.approx(
        60.0 / 360.0
    )
    # d1=29 (non-30) -> D1=29; d2=31 -> D2 stays 31!
    assert year_fraction(date(2025, 1, 29), date(2025, 3, 31), DayCountConvention.THIRTY_360) == pytest.approx(
        62.0 / 360.0
    )
    # February end with no Feb adjustment: Jan 31 -> Feb 28 gives D1=30, D2=28 -> 28/360
    assert year_fraction(date(2025, 1, 31), date(2025, 2, 28), DayCountConvention.THIRTY_360) == pytest.approx(
        28.0 / 360.0
    )
    # Leap Feb 29 -> Mar 31: D1=29, D2=31 -> 30 + (31 - 29) = 32/360
    assert year_fraction(date(2024, 2, 29), date(2024, 3, 31), DayCountConvention.THIRTY_360) == pytest.approx(
        32.0 / 360.0
    )


def test_act_act_isda_leap_year_split() -> None:
    """Verify ACT/ACT ISDA splits across leap (366) and non-leap (365) calendar years."""
    # 2024-07-01 to 2025-07-01: 184 days in 2024 (leap), 181 days in 2025 (non-leap)
    yf = year_fraction(date(2024, 7, 1), date(2025, 7, 1), DayCountConvention.ACT_ACT_ISDA)
    assert yf == pytest.approx(184.0 / 366.0 + 181.0 / 365.0, abs=1e-12)


def test_month_end_schedule_no_drift_and_short_first_stub() -> None:
    """Backward schedule from maturity preserves 31st after passing through Feb/Apr, and handles short stub."""
    bond = BondSpec(
        bond_id="MONTHEND-1",
        bond_type=BondType.FIXED,
        issue_date=date(2023, 10, 15),  # creates short first stub (Oct 15 -> Feb 29)
        maturity_date=date(2025, 8, 31),
        coupon_rate=0.05,
        frequency=2,
        day_count=DayCountConvention.ACT_365F,
        face_value=100.0,
    )
    cfs = generate_cash_flows(bond)
    pay_dates = [cf.pay_date for cf in cfs]
    assert pay_dates == [
        date(2024, 2, 29),
        date(2024, 8, 31),
        date(2025, 2, 28),
        date(2025, 8, 31),
    ]
    # Short first stub: 2023-10-15 to 2024-02-29 = 137 days
    assert cfs[0].coupon_amount == pytest.approx(100.0 * 0.05 * (137.0 / 365.0), abs=1e-12)


def test_settlement_on_coupon_date_and_negative_rates() -> None:
    """Cash flow on settlement date is excluded, accrued is 0, and negative rates work."""
    bond = BondSpec(
        bond_id="NEG-1",
        bond_type=BondType.FIXED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
        coupon_rate=0.04,
        frequency=1,
        day_count=DayCountConvention.ACT_365F,
        face_value=100.0,
    )
    curve = ZeroCurve(tenors_years=(0.5, 2.0), zero_rates=(-0.01, -0.005))
    # Settle on first coupon date 2026-01-01 -> only 2027-01-01 flow (104.0) remains
    res = price_from_spread(bond, curve, date(2026, 1, 1), spread_bps=-25.0)
    assert res.accrued_interest == 0.0
    # Interpolation at t=1.0: -0.01 + (-0.005 - (-0.01)) * (1.0 - 0.5) / 1.5 = -0.01 + 0.005/3
    r_1y = -0.01 + (0.005 / 3.0)
    expected = 104.0 * math.exp(-(r_1y - 0.0025) * 1.0)
    assert res.dirty_price == pytest.approx(expected, abs=1e-12)
    assert res.clean_price == pytest.approx(expected, abs=1e-12)


def test_curve_interpolation_and_flat_extrapolation() -> None:
    """ZeroCurve interpolates linearly inside and extrapolates flat outside."""
    curve = ZeroCurve(tenors_years=(1.0, 3.0), zero_rates=(0.02, 0.04))
    assert curve.zero_rate(0.25) == pytest.approx(0.02)
    assert curve.zero_rate(1.0) == pytest.approx(0.02)
    assert curve.zero_rate(2.0) == pytest.approx(0.03)
    assert curve.zero_rate(3.0) == pytest.approx(0.04)
    assert curve.zero_rate(10.0) == pytest.approx(0.04)


def test_price_monotone_and_round_trips() -> None:
    """Price strictly falls as spread rises; spread<->price round-trips within 1e-8."""
    bonds = [
        BondSpec("F", BondType.FIXED, date(2025, 1, 1), date(2030, 1, 1), 0.055, 2, DayCountConvention.ACT_ACT_ISDA),
        BondSpec("Z", BondType.ZERO, date(2025, 1, 1), date(2029, 1, 1), 0.0, 0, DayCountConvention.ACT_365F),
        BondSpec("A", BondType.AMORTISING, date(2025, 1, 1), date(2028, 1, 1), 0.06, 2, DayCountConvention.THIRTY_360),
    ]
    curve = ZeroCurve(tenors_years=(0.5, 2.0, 5.0), zero_rates=(0.03, 0.035, 0.042))
    settle = date(2025, 4, 10)
    spreads = [-200.0, 0.0, 175.5, 12000.0]

    for bond in bonds:
        prices = [price_from_spread(bond, curve, settle, s).clean_price for s in spreads]
        assert all(p1 > p2 for p1, p2 in zip(prices, prices[1:]))

        for s in spreads:
            p = price_from_spread(bond, curve, settle, s).clean_price
            s_solved = spread_from_price(bond, curve, settle, p)
            p_round = price_from_spread(bond, curve, settle, s_solved).clean_price
            assert s_solved == pytest.approx(s, abs=1e-8)
            assert p_round == pytest.approx(p, abs=1e-8)


def test_duration_and_dv01_match_finite_differences() -> None:
    """Analytical modified duration and DV01 match central finite differences."""
    bond = BondSpec(
        bond_id="DUR-1",
        bond_type=BondType.FIXED,
        issue_date=date(2024, 6, 15),
        maturity_date=date(2029, 6, 15),
        coupon_rate=0.065,
        frequency=2,
        day_count=DayCountConvention.THIRTY_360,
        face_value=1000.0,
    )
    curve = ZeroCurve(tenors_years=(1.0, 5.0), zero_rates=(0.04, 0.045))
    settle = date(2025, 9, 1)
    spread = 225.0

    eps_bps = 0.01  # 0.01 bps = 1e-6 in rate
    p0 = price_from_spread(bond, curve, settle, spread).dirty_price
    p_up = price_from_spread(bond, curve, settle, spread + eps_bps).dirty_price
    p_dn = price_from_spread(bond, curve, settle, spread - eps_bps).dirty_price

    fd_mod_dur = -((p_up - p_dn) / (2.0 * eps_bps * 1e-4)) / p0
    fd_dv01 = -((p_up - p_dn) / (2.0 * eps_bps)) * (100.0 / bond.face_value)

    assert modified_duration(bond, curve, settle, spread) == pytest.approx(fd_mod_dur, rel=1e-7)
    assert dv01(bond, curve, settle, spread) == pytest.approx(fd_dv01, rel=1e-7)


def test_invalid_inputs_and_unreachable_prices() -> None:
    """Reject NaN/inf, bad dates, bad amortisation, and unreachable prices."""
    bond = BondSpec(
        bond_id="VAL-1",
        bond_type=BondType.FIXED,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2027, 1, 1),
        coupon_rate=0.05,
        frequency=2,
        day_count=DayCountConvention.ACT_365F,
    )
    curve = ZeroCurve(tenors_years=(1.0, 3.0), zero_rates=(0.03, 0.04))

    # Settlement on issue_date is allowed
    assert accrued_interest(bond, date(2025, 1, 1)) == 0.0

    # Settlement before issue or on/after maturity rejected
    with pytest.raises(ValueError, match="before issue_date"):
        price_from_spread(bond, curve, date(2024, 12, 31), 100.0)
    with pytest.raises(ValueError, match="before maturity_date"):
        price_from_spread(bond, curve, date(2027, 1, 1), 100.0)

    # NaN and inf rejected
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="finite"):
            price_from_spread(bond, curve, date(2025, 6, 1), bad)
        with pytest.raises(ValueError, match="finite"):
            spread_from_price(bond, curve, date(2025, 6, 1), bad)
        with pytest.raises(ValueError, match="finite"):
            ZeroCurve(tenors_years=(1.0,), zero_rates=(bad,))

    # Amortisation schedule not repaying principal exactly rejected
    with pytest.raises(ValueError, match="repay face_value"):
        BondSpec(
            bond_id="BAD-AMORT",
            bond_type=BondType.AMORTISING,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2026, 1, 1),
            coupon_rate=0.05,
            frequency=2,
            day_count=DayCountConvention.ACT_365F,
            face_value=100.0,
            amortisation_schedule=(40.0, 50.0),
        )

    # Unreachable prices rejected
    with pytest.raises(ValueError, match="positive"):
        spread_from_price(bond, curve, date(2025, 6, 1), -50.0)

    p_too_high = price_from_spread(bond, curve, date(2025, 6, 1), SPREAD_BRACKET_MIN_BPS).clean_price + 1.0
    with pytest.raises(ValueError, match="exceeds maximum"):
        spread_from_price(bond, curve, date(2025, 6, 1), p_too_high)

    p_too_low = price_from_spread(bond, curve, date(2025, 6, 1), SPREAD_BRACKET_MAX_BPS).clean_price * 0.5
    with pytest.raises(ValueError, match="below minimum"):
        spread_from_price(bond, curve, date(2025, 6, 1), p_too_low)
