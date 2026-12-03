"""Tests for conformal uncertainty calibration, ACI nesting, staleness, and small-set handling."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from trustprice.bonds import BondSpec, BondType, DayCountConvention, ZeroCurve
from trustprice.data import DEFAULT_CAL_END_DATE, DEFAULT_TRAIN_END_DATE, generate_synthetic_market
from trustprice.models import FEATURE_COLUMNS, MonotonicSpreadModel, TradeHistoryIndex, solve_observed_trade_spreads
from trustprice.uncertainty import (
    COVERAGE_LEVELS,
    AdaptiveConformalUpdater,
    SigmaEstimator,
    SplitConformalCalibrator,
    evaluate_uncertainty,
    finite_sample_quantile,
    spread_bounds_to_price_bounds,
)
from trustprice.uncertainty.conformal import DAYS_SINCE_TRADE_IDX, SIGMA_FEATURE_INDICES


def test_days_since_trade_excluded_from_sigma_model() -> None:
    """sigma(x) must not use days_since_last_bond_trade; only staleness factor does."""
    assert DAYS_SINCE_TRADE_IDX not in SIGMA_FEATURE_INDICES
    assert len(SIGMA_FEATURE_INDICES) == len(FEATURE_COLUMNS) - 1


def test_finite_sample_quantile_and_small_calibration_pool() -> None:
    """Finite-sample rank k = ceil((n+1)*(1-alpha)) returns None when k > n."""
    scores = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    # n=5, alpha=0.05 -> ceil(6 * 0.95) = 6 > 5 -> None (unbounded)
    assert finite_sample_quantile(scores, 0.05) is None
    # n=5, alpha=0.20 -> ceil(6 * 0.80) = 5 <= 5 -> 5.0
    assert finite_sample_quantile(scores, 0.20) == 5.0

    # Pool fallback & INSUFFICIENT_CALIBRATION when global is too small
    sigma_est = SigmaEstimator(seed=42)
    sigma_est.is_fitted = True
    cal = SplitConformalCalibrator(sigma_est)
    cal.scores_by_tier = {
        "liquid": np.array([1.0, 2.0, 3.0]),
        "semi_liquid": np.array([1.5, 2.5]),
        "illiquid": np.array([3.0]),
    }
    cal.global_scores = np.concatenate(list(cal.scores_by_tier.values()))  # n=6
    cal.is_calibrated = True

    # At alpha=0.05 (95%), n=6 -> ceil(7*0.95)=7 > 6 -> INSUFFICIENT_CALIBRATION
    q95, src95 = cal.quantile_for_tier("illiquid", 0.05)
    assert q95 is None
    assert "INSUFFICIENT_CALIBRATION" in src95

    # At alpha=0.20 (80%), illiquid n=1 -> semi_liquid+illiquid n=3 -> global n=6 (ceil(7*0.8)=6 <= 6)
    q80, src80 = cal.quantile_for_tier("illiquid", 0.20)
    assert q80 is not None
    assert src80.startswith("pooled:global")


def test_spread_to_price_bounds_reverses_and_handles_infinite() -> None:
    """Price bounds reverse spread order and never pass inf to price_from_spread."""
    bond = BondSpec("B1", BondType.FIXED, date(2025, 1, 1), date(2028, 1, 1), 0.05, 2, DayCountConvention.ACT_365F)
    curve = ZeroCurve((1.0, 5.0), (0.04, 0.045))
    settle = date(2025, 6, 1)

    p_pt, p_lo, p_hi = spread_bounds_to_price_bounds(bond, curve, settle, 150.0, 100.0, 200.0)
    assert p_lo is not None and p_hi is not None
    assert p_lo <= p_pt <= p_hi

    # Unbounded spread interval must not raise or call pricer with inf
    p_pt_inf, p_lo_inf, p_hi_inf = spread_bounds_to_price_bounds(
        bond, curve, settle, 150.0, float("-inf"), float("inf")
    )
    assert p_pt_inf == pytest.approx(p_pt)
    assert p_lo_inf is None and p_hi_inf is None


def test_aci_nesting_holds_under_random_updates() -> None:
    """interval(80) <= interval(90) <= interval(95) holds for ACI across random update sequences."""
    rng = np.random.default_rng(123)
    sigma_est = SigmaEstimator(seed=42)
    sigma_est.is_fitted = True
    cal = SplitConformalCalibrator(sigma_est)
    cal.scores_by_tier = {"liquid": np.linspace(0.1, 3.0, 100), "semi_liquid": np.linspace(0.2, 4.0, 100), "illiquid": np.linspace(0.3, 5.0, 100)}
    cal.global_scores = np.concatenate(list(cal.scores_by_tier.values()))
    cal.is_calibrated = True

    aci = AdaptiveConformalUpdater()
    for _ in range(150):
        # Update levels independently with random miscoverage events
        for l_idx in range(3):
            aci.update(l_idx, bool(rng.random() < 0.25))
        nested = aci.current_nested_quantiles(cal, "illiquid")
        qs = [q for q, _ in nested]
        assert all(q is not None for q in qs)
        assert qs[0] <= qs[1] <= qs[2]


def test_staleness_monotonic_and_determinism() -> None:
    """Staleness factor never narrows intervals; same input gives identical output."""
    market = generate_synthetic_market(seed=42, n_bonds=40)
    solved = solve_observed_trade_spreads(market.dataset)
    train_df = solved.trades[solved.trades["trade_date"] < DEFAULT_TRAIN_END_DATE].reset_index(drop=True)

    s1 = SigmaEstimator(seed=42).fit(train_df, market.dataset.bonds)
    s2 = SigmaEstimator(seed=42).fit(train_df, market.dataset.bonds)
    assert s1.staleness_coef == pytest.approx(s2.staleness_coef)
    assert s1.staleness_coef >= 0.0

    days_grid = [0.0, 1.0, 7.0, 30.0, 90.0, 365.0]
    factors = [s1.staleness_factor(d) for d in days_grid]
    assert all(f1 <= f2 + 1e-12 for f1, f2 in zip(factors, factors[1:]))

    # Check predict_sigma_from_full_features determinism and non-decreasing in days
    X_row = np.ones((len(days_grid), len(FEATURE_COLUMNS)), dtype=np.float64) * 2.0
    X_row[:, DAYS_SINCE_TRADE_IDX] = days_grid
    sig1 = s1.predict_sigma_from_full_features(X_row)
    sig2 = s2.predict_sigma_from_full_features(X_row)
    np.testing.assert_allclose(sig1, sig2)
    assert all(a <= b + 1e-12 for a, b in zip(sig1, sig1[1:]))


def test_evaluate_uncertainty_end_to_end_and_invariants() -> None:
    """End-to-end uncertainty evaluation runs cleanly and satisfies nesting/coverage structure."""
    market = generate_synthetic_market(seed=42, n_bonds=40)
    rep = evaluate_uncertainty(market)
    assert rep.staleness_coef >= 0.0
    assert set(rep.obs_metrics["method"]) == {"quantile", "conformal_static", "conformal_aci"}
    assert set(rep.obs_metrics["level"]) == set(COVERAGE_LEVELS)

    # On overall, bounded mean width must be non-decreasing across 80% <= 90% <= 95%
    for method in ("quantile", "conformal_static", "conformal_aci"):
        sub = rep.obs_metrics[(rep.obs_metrics["method"] == method) & (rep.obs_metrics["group"] == "overall")].sort_values("level")
        widths = sub["mean_width_bps"].to_numpy()
        assert widths[0] <= widths[1] + 1e-9 <= widths[2] + 1e-9
