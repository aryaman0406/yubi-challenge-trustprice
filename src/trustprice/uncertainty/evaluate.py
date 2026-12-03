"""Walk-forward uncertainty evaluation comparing Quantile, Static Conformal, and ACI."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from trustprice.data.splits import (
    DEFAULT_CAL_END_DATE,
    DEFAULT_TRAIN_END_DATE,
    START_DATE,
    STRESS_END_DAY_IDX,
    STRESS_START_DAY_IDX,
)
from trustprice.data.synthetic import SyntheticMarketResult
from trustprice.models.features import (
    FEATURE_COLUMNS,
    TradeHistoryIndex,
    build_bond_specs,
    build_daily_curves,
    build_rating_timeline,
    point_in_time_rating,
    solve_observed_trade_spreads,
)
from trustprice.models.ml_model import BondQuery, MonotonicSpreadModel, _build_ladder_features_for_query
from trustprice.uncertainty.conformal import (
    COVERAGE_LEVELS,
    AdaptiveConformalUpdater,
    SigmaEstimator,
    SplitConformalCalibrator,
)
from trustprice.uncertainty.quantile_baseline import UncalibratedQuantileModel


@dataclass(frozen=True)
class UncertaintyReport:
    """Complete uncertainty calibration report for one seed."""

    seed: int
    staleness_coef: float
    calibration_sources: dict[str, dict[float, str]]
    obs_metrics: pd.DataFrame
    truth_metrics: pd.DataFrame
    elapsed_sec: float


def winkler_score(
    actual: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    alpha: float,
) -> np.ndarray:
    """Compute per-sample Winkler interval score."""
    width = upper - lower
    below = np.maximum(0.0, lower - actual)
    above = np.maximum(0.0, actual - upper)
    return width + (2.0 / alpha) * (below + above)


def _extract_feature_matrix(
    queries: list[BondQuery],
    spread_model: MonotonicSpreadModel,
    history: TradeHistoryIndex,
) -> np.ndarray:
    """Build (N, n_features) matrix at each query's actual point-in-time rating."""
    X = np.empty((len(queries), len(FEATURE_COLUMNS)), dtype=np.float64)
    mkt_cache: dict[date, float] = {}
    for i, q in enumerate(queries):
        from trustprice.data.schema import RATING_TO_INT

        r_idx = RATING_TO_INT[q.rating]
        lx, _, _, _, _, _ = _build_ladder_features_for_query(q, spread_model.baseline, history, mkt_cache)
        X[i, :] = lx[r_idx, :]
    return X


def _stress_period_label(d: date) -> str:
    day_idx = (d - START_DATE).days
    if day_idx < STRESS_START_DAY_IDX:
        return "before_stress"
    if day_idx <= STRESS_END_DAY_IDX:
        return "during_stress"
    return "after_stress"


def _summarize_uncertainty_table(
    actual: np.ndarray,
    tiers: np.ndarray,
    dates: list[date],
    groups: list[tuple[str, np.ndarray]],
    bounds_by_method: dict[str, dict[float, tuple[np.ndarray, np.ndarray]]],
) -> pd.DataFrame:
    """Summarize coverage, bounded mean width, Winkler score, and unbounded counts."""
    rows: list[dict[str, object]] = []
    for method, lvl_map in bounds_by_method.items():
        for lvl, (lo_arr, hi_arr) in lvl_map.items():
            alpha = 1.0 - lvl
            for grp_name, mask in groups:
                n = int(np.sum(mask))
                if n == 0:
                    continue
                act_g = actual[mask]
                lo_g = lo_arr[mask]
                hi_g = hi_arr[mask]
                bounded = np.isfinite(lo_g) & np.isfinite(hi_g)
                unbounded_n = int(np.sum(~bounded))

                covered = (act_g >= lo_g) & (act_g <= hi_g)
                coverage = float(np.mean(covered))

                if np.any(bounded):
                    widths = hi_g[bounded] - lo_g[bounded]
                    mean_w = round(float(np.mean(widths)), 2)
                    winkler = round(
                        float(np.mean(winkler_score(act_g[bounded], lo_g[bounded], hi_g[bounded], alpha))),
                        2,
                    )
                else:
                    mean_w = float("nan")
                    winkler = float("nan")

                rows.append(
                    {
                        "method": method,
                        "level": lvl,
                        "group": grp_name,
                        "n": n,
                        "unbounded_n": unbounded_n,
                        "coverage": round(coverage, 4),
                        "mean_width_bps": mean_w,
                        "winkler_score": winkler,
                    }
                )
    return pd.DataFrame(rows)


def evaluate_uncertainty(market: SyntheticMarketResult) -> UncertaintyReport:
    """Fit models on train, calibrate on calibration, and evaluate walk-forward on test."""
    t0 = time.perf_counter()
    dataset = market.dataset
    bond_specs = build_bond_specs(dataset.bonds)
    daily_curves = build_daily_curves(dataset.curves)
    rating_timeline = build_rating_timeline(dataset.rating_events)

    solved = solve_observed_trade_spreads(
        dataset, bond_specs=bond_specs, daily_curves=daily_curves, rating_timeline=rating_timeline
    )
    all_solved = solved.trades

    train_solved = all_solved[all_solved["trade_date"] < DEFAULT_TRAIN_END_DATE].reset_index(drop=True)
    cal_solved = all_solved[
        (all_solved["trade_date"] >= DEFAULT_TRAIN_END_DATE)
        & (all_solved["trade_date"] < DEFAULT_CAL_END_DATE)
    ].reset_index(drop=True)
    test_solved = all_solved[all_solved["trade_date"] >= DEFAULT_CAL_END_DATE].reset_index(drop=True)

    # 1. Fit point spread model, out-of-fold sigma(x), and quantile baseline on train ONLY
    spread_model = MonotonicSpreadModel(seed=market.seed).fit(train_solved, dataset.bonds)
    sigma_est = SigmaEstimator(seed=market.seed).fit(train_solved, dataset.bonds)
    quantile_model = UncalibratedQuantileModel(seed=market.seed).fit(
        train_solved, dataset.bonds, spread_model.baseline
    )

    history = TradeHistoryIndex(all_solved)

    # 2. Calibrate normalised split conformal on calibration data ONLY
    calibrator = SplitConformalCalibrator(sigma_est).calibrate(
        cal_solved, dataset.bonds, spread_model, history, market.bond_liquidity
    )

    cal_sources: dict[str, dict[float, str]] = {}
    for tier in ("liquid", "semi_liquid", "illiquid"):
        nested = calibrator.nested_quantiles_for_tier(tier)
        cal_sources[tier] = {lvl: src for lvl, (_, src) in zip(COVERAGE_LEVELS, nested)}

    bonds_meta = {
        str(r.bond_id): (
            float(r.coupon_rate),
            str(r.bond_type),
            str(r.day_count),
            str(r.sector),
            str(r.rating),
        )
        for r in dataset.bonds.itertuples(index=False)
    }

    # Build observed test queries and hidden-truth test queries
    obs_queries = [
        BondQuery(
            bond_id=str(r.bond_id),
            as_of_date=r.trade_date,
            rating=str(r.rating),
            sector=str(r.sector),
            tenor_years=float(r.tenor_years),
            coupon_rate=bonds_meta[str(r.bond_id)][0],
            bond_type=bonds_meta[str(r.bond_id)][1],
            day_count=bonds_meta[str(r.bond_id)][2],
        )
        for r in test_solved.itertuples(index=False)
    ]
    test_truth = market.evaluation_truth[
        market.evaluation_truth["as_of_date"] >= DEFAULT_CAL_END_DATE
    ].reset_index(drop=True)
    truth_queries: list[BondQuery] = []
    for r in test_truth.itertuples(index=False):
        bid = str(r.bond_id)
        d = r.as_of_date
        coupon, btype, dc, sector, init_rating = bonds_meta[bid]
        pit_r = point_in_time_rating(bid, d, init_rating, rating_timeline)
        tenor = (bond_specs[bid].maturity_date - d).days / 365.0
        truth_queries.append(
            BondQuery(
                bond_id=bid,
                as_of_date=d,
                rating=pit_r,
                sector=sector,
                tenor_years=tenor,
                coupon_rate=coupon,
                bond_type=btype,
                day_count=dc,
            )
        )

    # Point predictions, sigmas, and uncalibrated quantile bounds
    obs_preds, _, _, _, _, _ = spread_model.predict_batch(obs_queries, history)
    obs_X = _extract_feature_matrix(obs_queries, spread_model, history)
    obs_sigmas = sigma_est.predict_sigma_from_full_features(obs_X)
    obs_q_bounds = quantile_model.predict_intervals_batch(obs_X, obs_preds)

    truth_preds, _, _, _, _, _ = spread_model.predict_batch(truth_queries, history)
    truth_X = _extract_feature_matrix(truth_queries, spread_model, history)
    truth_sigmas = sigma_est.predict_sigma_from_full_features(truth_X)
    truth_q_bounds = quantile_model.predict_intervals_batch(truth_X, truth_preds)

    # Static split conformal bounds
    obs_tiers = np.array([market.bond_liquidity.get(str(b), "illiquid") for b in test_solved["bond_id"]])
    truth_tiers = test_truth["liquidity_tier"].to_numpy(dtype=object)

    def _build_static_bounds(
        preds: np.ndarray, sigmas: np.ndarray, tiers: np.ndarray
    ) -> dict[float, tuple[np.ndarray, np.ndarray]]:
        out: dict[float, tuple[np.ndarray, np.ndarray]] = {}
        tier_qs = {t: calibrator.nested_quantiles_for_tier(t) for t in ("liquid", "semi_liquid", "illiquid")}
        for l_idx, lvl in enumerate(COVERAGE_LEVELS):
            lo = np.full(len(preds), -np.inf, dtype=np.float64)
            hi = np.full(len(preds), np.inf, dtype=np.float64)
            for t in ("liquid", "semi_liquid", "illiquid"):
                q_val, _ = tier_qs[t][l_idx]
                if q_val is not None:
                    m = tiers == t
                    lo[m] = preds[m] - q_val * sigmas[m]
                    hi[m] = preds[m] + q_val * sigmas[m]
            out[lvl] = (lo, hi)
        return out

    obs_static = _build_static_bounds(obs_preds, obs_sigmas, obs_tiers)
    truth_static = _build_static_bounds(truth_preds, truth_sigmas, truth_tiers)

    # Adaptive conformal (ACI): date-by-date causal updates on observed trades ONLY
    aci = AdaptiveConformalUpdater()
    obs_aci = {lvl: (np.full(len(obs_preds), -np.inf), np.full(len(obs_preds), np.inf)) for lvl in COVERAGE_LEVELS}
    truth_aci = {lvl: (np.full(len(truth_preds), -np.inf), np.full(len(truth_preds), np.inf)) for lvl in COVERAGE_LEVELS}

    obs_dates_arr = test_solved["trade_date"].to_numpy()
    truth_dates_arr = test_truth["as_of_date"].to_numpy()
    obs_actuals = test_solved["observed_spread_bps"].to_numpy(dtype=np.float64)
    all_test_dates = sorted(set(obs_dates_arr.tolist()) | set(truth_dates_arr.tolist()))

    for d in all_test_dates:
        tier_qs_today = {
            t: aci.current_nested_quantiles(calibrator, t) for t in ("liquid", "semi_liquid", "illiquid")
        }

        # 1. Issue all intervals for date d
        obs_mask_d = obs_dates_arr == d
        truth_mask_d = truth_dates_arr == d

        for l_idx, lvl in enumerate(COVERAGE_LEVELS):
            for t in ("liquid", "semi_liquid", "illiquid"):
                q_val, _ = tier_qs_today[t][l_idx]
                if q_val is not None:
                    mo = obs_mask_d & (obs_tiers == t)
                    if np.any(mo):
                        obs_aci[lvl][0][mo] = obs_preds[mo] - q_val * obs_sigmas[mo]
                        obs_aci[lvl][1][mo] = obs_preds[mo] + q_val * obs_sigmas[mo]
                    mt = truth_mask_d & (truth_tiers == t)
                    if np.any(mt):
                        truth_aci[lvl][0][mt] = truth_preds[mt] - q_val * truth_sigmas[mt]
                        truth_aci[lvl][1][mt] = truth_preds[mt] + q_val * truth_sigmas[mt]

        # 2. After issuing all date-d intervals, update alpha_t from date-d observed trades only
        if np.any(obs_mask_d):
            idx_d = np.where(obs_mask_d)[0]
            for idx in idx_d:
                act = obs_actuals[idx]
                for l_idx, lvl in enumerate(COVERAGE_LEVELS):
                    lo_i = obs_aci[lvl][0][idx]
                    hi_i = obs_aci[lvl][1][idx]
                    miscovered = bool(act < lo_i or act > hi_i)
                    aci.update(l_idx, miscovered)

    cold_bonds = set(
        market.evaluation_truth.loc[market.evaluation_truth["is_cold_start_issuer"], "bond_id"]
    )
    obs_periods = np.array([_stress_period_label(d) for d in test_solved["trade_date"]])
    obs_cold = test_solved["bond_id"].isin(cold_bonds).to_numpy()
    obs_ratings = test_solved["rating"].to_numpy(dtype=object)
    obs_groups: list[tuple[str, np.ndarray]] = [
        ("overall", np.ones(len(obs_preds), dtype=bool)),
        ("liquid", obs_tiers == "liquid"),
        ("semi_liquid", obs_tiers == "semi_liquid"),
        ("illiquid", obs_tiers == "illiquid"),
        ("cold_start", obs_cold),
        ("before_stress", obs_periods == "before_stress"),
        ("during_stress", obs_periods == "during_stress"),
        ("after_stress", obs_periods == "after_stress"),
    ]
    for r in ("AAA", "AA", "A", "BBB", "BB", "B"):
        obs_groups.append((f"rating:{r}", obs_ratings == r))

    obs_metrics = _summarize_uncertainty_table(
        obs_actuals,
        obs_tiers,
        test_solved["trade_date"].tolist(),
        obs_groups,
        {"quantile": obs_q_bounds, "conformal_static": obs_static, "conformal_aci": obs_aci},
    )

    truth_actuals = test_truth["true_spread_bps"].to_numpy(dtype=np.float64)
    truth_periods = np.array([_stress_period_label(d) for d in test_truth["as_of_date"]])
    truth_never = test_truth["is_never_traded"].to_numpy(dtype=bool)
    truth_cold = test_truth["is_cold_start_issuer"].to_numpy(dtype=bool)
    truth_ratings = np.array([q.rating for q in truth_queries], dtype=object)

    truth_groups: list[tuple[str, np.ndarray]] = [
        ("overall", np.ones(len(truth_preds), dtype=bool)),
        ("liquid", truth_tiers == "liquid"),
        ("semi_liquid", truth_tiers == "semi_liquid"),
        ("illiquid", truth_tiers == "illiquid"),
        ("never_traded", truth_never),
        ("cold_start", truth_cold),
        ("before_stress", truth_periods == "before_stress"),
        ("during_stress", truth_periods == "during_stress"),
        ("after_stress", truth_periods == "after_stress"),
    ]
    for r in ("AAA", "AA", "A", "BBB", "BB", "B"):
        truth_groups.append((f"rating:{r}", truth_ratings == r))

    truth_metrics = _summarize_uncertainty_table(
        truth_actuals,
        truth_tiers,
        test_truth["as_of_date"].tolist(),
        truth_groups,
        {"quantile": truth_q_bounds, "conformal_static": truth_static, "conformal_aci": truth_aci},
    )

    return UncertaintyReport(
        seed=market.seed,
        staleness_coef=sigma_est.staleness_coef,
        calibration_sources=cal_sources,
        obs_metrics=obs_metrics,
        truth_metrics=truth_metrics,
        elapsed_sec=time.perf_counter() - t0,
    )
