"""Tests for spread models: monotonicity property tests, outlier robustness, leakage, and evaluation."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from trustprice.data import DEFAULT_TRAIN_END_DATE, VALID_RATINGS, VALID_SECTORS, generate_synthetic_market
from trustprice.models import (
    BondQuery,
    MatrixBaselineModel,
    MonotonicSpreadModel,
    TradeHistoryIndex,
    evaluate_spread_models,
    solve_observed_trade_spreads,
)


@pytest.fixture(scope="module")
def trained_artifacts():
    market = generate_synthetic_market(seed=42, n_bonds=50)
    solved = solve_observed_trade_spreads(market.dataset)
    train_solved = solved.trades[solved.trades["trade_date"] < DEFAULT_TRAIN_END_DATE].reset_index(drop=True)
    model = MonotonicSpreadModel(seed=42).fit(train_solved, market.dataset.bonds)
    history = TradeHistoryIndex(solved.trades)
    return market, solved, train_solved, model, history


def test_ml_uses_early_stopping_false_and_fixed_seed(trained_artifacts) -> None:
    """HistGradientBoostingRegressor disables sklearn's random internal validation split."""
    _, _, _, model, _ = trained_artifacts
    assert model.model is not None
    assert model.model.early_stopping is False
    assert model.model.random_state == 42


def test_no_comparables_and_cold_start_fallback() -> None:
    """Empty history falls back to monotonic rating prior with zero comparables."""
    empty_trades = pd.DataFrame(
        columns=["trade_id", "bond_id", "trade_date", "clean_price", "volume", "observed_spread_bps", "rating", "rating_idx", "sector", "issuer_id", "tenor_years"]
    )
    baseline = MatrixBaselineModel().fit(empty_trades)
    empty_history = TradeHistoryIndex(empty_trades)

    preds = [
        baseline.predict(empty_history, date(2025, 1, 15), r_idx, "Financials", 4.0)
        for r_idx in range(len(VALID_RATINGS))
    ]
    assert all(p.effective_comp_count == 0.0 for p in preds)
    assert all(len(p.top_comparables) == 0 for p in preds)
    assert all(p1.spread_bps <= p2.spread_bps + 1e-9 for p1, p2 in zip(preds, preds[1:]))


def test_weighted_median_resists_outlier_print() -> None:
    """A single extreme outlier comparable does not corrupt the matrix baseline estimate."""
    trades = pd.DataFrame(
        [
            {"trade_id": "T1", "bond_id": "B1", "trade_date": date(2025, 1, 10), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 100.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I1", "tenor_years": 3.0},
            {"trade_id": "T2", "bond_id": "B2", "trade_date": date(2025, 1, 11), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 105.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I2", "tenor_years": 3.1},
            {"trade_id": "T3", "bond_id": "B3", "trade_date": date(2025, 1, 12), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 102.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I3", "tenor_years": 2.9},
            {"trade_id": "T4", "bond_id": "B4", "trade_date": date(2025, 1, 13), "clean_price": 90.0, "volume": 1e6, "observed_spread_bps": 950.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I4", "tenor_years": 3.0},
        ]
    )
    baseline = MatrixBaselineModel().fit(trades)
    history = TradeHistoryIndex(trades)
    pred = baseline.predict(history, date(2025, 1, 14), rating_idx=2, sector="Financials", tenor_years=3.0)
    assert 98.0 <= pred.spread_bps <= 110.0
    assert len(pred.top_comparables) == 4


def test_history_index_strictly_excludes_same_day_and_future_trades(trained_artifacts) -> None:
    """TradeHistoryIndex.cutoff_index and own_last_trade never include >= as_of_date."""
    _, solved, _, _, history = trained_artifacts
    sample_row = solved.trades.iloc[len(solved.trades) // 2]
    d = sample_row["trade_date"]
    end = history.cutoff_index(d)
    assert all(dt < d for dt in history.dates[:end])

    bid = str(sample_row["bond_id"])
    last_sp, days = history.own_last_trade(bid, d)
    if last_sp is not None:
        assert days >= 1.0


@given(
    sector=st.sampled_from(VALID_SECTORS),
    tenor=st.floats(min_value=0.25, max_value=12.0, allow_nan=False, allow_infinity=False),
    coupon=st.floats(min_value=0.0, max_value=0.12, allow_nan=False, allow_infinity=False),
    bond_type=st.sampled_from(["fixed", "zero", "amortising"]),
)
@settings(max_examples=25, deadline=None)
def test_rating_monotonicity_property_baseline_and_ml(
    trained_artifacts,
    sector: str,
    tenor: float,
    coupon: float,
    bond_type: str,
) -> None:
    """Worse rating never gives a tighter spread for either Baseline or ML, all else equal."""
    _, _, _, model, history = trained_artifacts
    as_of = date(2025, 8, 15)

    base_preds = []
    ml_preds = []
    for r in VALID_RATINGS:
        q = BondQuery(
            bond_id="PROP-BOND",
            as_of_date=as_of,
            rating=r,
            sector=sector,
            tenor_years=tenor,
            coupon_rate=0.0 if bond_type == "zero" else coupon,
            bond_type=bond_type,
            day_count="ACT/365F",
        )
        res = model.predict(q, history)
        base_preds.append(res.baseline.spread_bps)
        ml_preds.append(res.ml_spread_bps)

    assert all(b1 <= b2 + 1e-8 for b1, b2 in zip(base_preds, base_preds[1:]))
    assert all(m1 <= m2 + 1e-8 for m1, m2 in zip(ml_preds, ml_preds[1:]))


def test_evaluate_spread_models_runs_and_reports_all_groups() -> None:
    """Walk-forward evaluator scores observed trades and all active test truth rows."""
    market = generate_synthetic_market(seed=42, n_bonds=40)
    report = evaluate_spread_models(market)
    assert report.failed_solver_trades == 0
    assert set(report.truth_metrics["group"]) >= {
        "overall",
        "liquid",
        "semi_liquid",
        "illiquid",
        "never_traded",
        "cold_start",
        "normal",
        "stress",
    }
    assert set(report.obs_metrics["model"]) == {"baseline", "ml"}
