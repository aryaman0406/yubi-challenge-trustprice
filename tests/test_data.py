"""Tests for synthetic market generator, CSV schema validation, and zero-leakage splits."""

from __future__ import annotations

import io
from datetime import date

import pandas as pd
import pytest

from trustprice.data import (
    DEFAULT_CAL_END_DATE,
    DEFAULT_TRAIN_END_DATE,
    START_DATE,
    STRESS_END_DAY_IDX,
    STRESS_START_DAY_IDX,
    DataValidationError,
    generate_synthetic_market,
    get_point_in_time_rating,
    split_by_time,
    summarize_trade_counts,
    validate_and_load_csv,
)


def test_synthetic_market_determinism_and_unseen_seeds() -> None:
    """Same seed reproduces identical tables; different seeds produce distinct markets."""
    m1 = generate_synthetic_market(seed=42, n_bonds=40)
    m2 = generate_synthetic_market(seed=42, n_bonds=40)
    m3 = generate_synthetic_market(seed=99, n_bonds=40)

    pd.testing.assert_frame_equal(m1.dataset.bonds, m2.dataset.bonds)
    pd.testing.assert_frame_equal(m1.dataset.trades, m2.dataset.trades)
    pd.testing.assert_frame_equal(m1.evaluation_truth, m2.evaluation_truth)
    assert not m1.dataset.bonds["bond_id"].equals(m3.dataset.bonds["bond_id"]) or not m1.dataset.trades.equals(
        m3.dataset.trades
    )


def test_separate_rng_streams_preserve_bond_universe_under_stress() -> None:
    """Enabling stress_regime changes market factor/trades without altering bonds or ratings."""
    normal = generate_synthetic_market(seed=42, n_bonds=50, stress_regime=False)
    stress = generate_synthetic_market(seed=42, n_bonds=50, stress_regime=True)

    pd.testing.assert_frame_equal(normal.dataset.bonds, stress.dataset.bonds)
    pd.testing.assert_frame_equal(normal.dataset.rating_events, stress.dataset.rating_events)
    assert stress.evaluation_truth["true_spread_bps"].mean() > normal.evaluation_truth["true_spread_bps"].mean()


def test_no_simulator_internals_exposed_and_spreads_bounded() -> None:
    """MarketDataset never exposes hidden truth; true spreads stay in plausible bounds."""
    res = generate_synthetic_market(seed=42, n_bonds=60)
    forbidden = {
        "true_spread_bps",
        "true_clean_price",
        "issuer_effect",
        "market_factor",
        "is_never_traded",
        "is_cold_start_issuer",
        "is_stress_day",
        "liquidity_tier",
    }
    for df in (res.dataset.bonds, res.dataset.trades, res.dataset.curves, res.dataset.rating_events):
        assert forbidden.isdisjoint(set(df.columns))

    assert res.dataset.is_synthetic is True
    spreads = res.evaluation_truth["true_spread_bps"]
    assert (spreads >= 10.0).all()
    assert (spreads <= 2000.0).all()


def test_evaluation_truth_covers_never_traded_and_excludes_matured() -> None:
    """evaluation_truth has rows for never-traded bonds and excludes unissued/matured bonds."""
    res = generate_synthetic_market(seed=42, n_bonds=60)
    truth = res.evaluation_truth
    assert truth["is_never_traded"].any()
    never_traded_ids = set(truth.loc[truth["is_never_traded"], "bond_id"])
    assert never_traded_ids.isdisjoint(set(res.dataset.trades["bond_id"]))

    merged = truth.merge(res.dataset.bonds[["bond_id", "issue_date", "maturity_date"]], on="bond_id")
    assert (merged["as_of_date"] >= merged["issue_date"]).all()
    assert (merged["as_of_date"] < merged["maturity_date"]).all()


def test_time_splits_zero_leakage_cold_start_and_stress_window() -> None:
    """Verify strict chronological splits, cold-start holdout, and stress window inside test."""
    res = generate_synthetic_market(seed=42, n_bonds=80)
    splits = split_by_time(res.dataset)

    assert splits.train.trades["trade_date"].max() < DEFAULT_TRAIN_END_DATE
    assert splits.calibration.trades["trade_date"].min() >= DEFAULT_TRAIN_END_DATE
    assert splits.calibration.trades["trade_date"].max() < DEFAULT_CAL_END_DATE
    assert splits.test.trades["trade_date"].min() >= DEFAULT_CAL_END_DATE

    # Rating events in train/cal must not include future announcements
    if not splits.train.rating_events.empty:
        assert (splits.train.rating_events["announced_date"] < DEFAULT_TRAIN_END_DATE).all()
    if not splits.calibration.rating_events.empty:
        assert (splits.calibration.rating_events["announced_date"] < DEFAULT_CAL_END_DATE).all()

    # Cold-start issuers have zero trades in train
    cold_ids = set(res.evaluation_truth.loc[res.evaluation_truth["is_cold_start_issuer"], "bond_id"])
    assert cold_ids.isdisjoint(set(splits.train.trades["bond_id"]))

    # Stress window (days 600-660) sits inside test (>= 560) with normal test days before and after
    test_truth = res.evaluation_truth[res.evaluation_truth["as_of_date"] >= DEFAULT_CAL_END_DATE].copy()
    test_truth["day_idx"] = test_truth["as_of_date"].apply(lambda d: (d - START_DATE).days)
    stress_days = test_truth.loc[test_truth["is_stress_day"], "day_idx"]
    normal_days = test_truth.loc[~test_truth["is_stress_day"], "day_idx"]
    assert stress_days.min() >= STRESS_START_DAY_IDX
    assert stress_days.max() <= STRESS_END_DAY_IDX
    assert (normal_days < STRESS_START_DAY_IDX).any()
    assert (normal_days > STRESS_END_DAY_IDX).any()

    counts_df, _ = summarize_trade_counts(splits, res.bond_liquidity)
    assert set(counts_df["split"]) == {"train", "calibration", "test"}


def test_point_in_time_rating_ignores_future_announcements() -> None:
    """Point-in-time rating lookup only sees events announced on or before as_of_date."""
    events = pd.DataFrame(
        [
            {"bond_id": "B1", "announced_date": date(2024, 6, 1), "new_rating": "BBB"},
            {"bond_id": "B1", "announced_date": date(2025, 2, 1), "new_rating": "BB"},
        ]
    )
    assert get_point_in_time_rating("B1", date(2024, 5, 31), events, "A") == "A"
    assert get_point_in_time_rating("B1", date(2024, 6, 1), events, "A") == "BBB"
    assert get_point_in_time_rating("B1", date(2025, 1, 15), events, "A") == "BBB"
    assert get_point_in_time_rating("B1", date(2025, 2, 1), events, "A") == "BB"


def test_csv_schema_validation_and_bad_row_rejection() -> None:
    """Valid CSVs load cleanly; bad rows are rejected with structured reasons."""
    bonds_csv = io.StringIO(
        "bond_id,bond_type,issue_date,maturity_date,coupon_rate,frequency,day_count,face_value,sector,issuer_id,rating\n"
        "B1,fixed,2024-01-01,2028-01-01,0.05,2,ACT/365F,100,Financials,ISS-1,A\n"
        "B2,fixed,2026-01-01,2025-01-01,0.05,2,ACT/365F,100,Financials,ISS-2,A\n"
        "B3,fixed,2024-01-01,2028-01-01,0.05,2,ACT/365F,100,Tech,ISS-3,INVALID\n"
    )
    trades_csv = io.StringIO(
        "trade_id,bond_id,trade_date,clean_price,volume\n"
        "T1,B1,2024-06-01,99.5,100000\n"
        "T2,UNKNOWN,2024-06-01,99.5,100000\n"
        "T3,B1,2028-01-01,100.0,100000\n"
        "T4,B1,2024-06-01,nan,100000\n"
    )
    curves_csv = io.StringIO(
        "curve_date,tenor_years,zero_rate\n"
        "2024-06-01,1.0,0.04\n"
        "2024-06-01,-1.0,0.04\n"
    )

    with pytest.raises(DataValidationError, match="error"):
        validate_and_load_csv(bonds_csv, trades_csv, curves_csv, strict=True)

    ds, errs = validate_and_load_csv(bonds_csv, trades_csv, curves_csv, strict=False)
    assert len(ds.bonds) == 1
    assert len(ds.trades) == 1
    assert len(ds.curves) == 1
    assert len(errs) == 6
