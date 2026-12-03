"""Normalised split conformal prediction and adaptive conformal inference (ACI)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.ensemble import HistGradientBoostingRegressor

from trustprice.bonds.curve import ZeroCurve
from trustprice.bonds.pricing import SPREAD_BRACKET_MAX_BPS, SPREAD_BRACKET_MIN_BPS, price_from_spread
from trustprice.bonds.schedule import BondSpec
from trustprice.data.schema import VALID_RATINGS
from trustprice.models.baseline import MatrixBaselineModel
from trustprice.models.features import FEATURE_COLUMNS, TradeHistoryIndex
from trustprice.models.ml_model import BondQuery, MonotonicSpreadModel, _build_ladder_features_for_query

# Exclude days_since_last_bond_trade from sigma(x) so only the staleness factor uses it.
SIGMA_FEATURE_INDICES: tuple[int, ...] = tuple(
    idx for idx, col in enumerate(FEATURE_COLUMNS) if col != "days_since_last_bond_trade"
)
DAYS_SINCE_TRADE_IDX: int = FEATURE_COLUMNS.index("days_since_last_bond_trade")
SIGMA_FLOOR_BPS = 5.0
COVERAGE_LEVELS: tuple[float, ...] = (0.80, 0.90, 0.95)


@dataclass(frozen=True)
class SpreadInterval:
    """Calibrated spread and price interval for a single prediction."""

    level: float
    point_spread_bps: float
    spread_lower_bps: float
    spread_upper_bps: float
    point_clean_price: float | None
    price_lower: float | None
    price_upper: float | None
    status: str  # "OK" or "INSUFFICIENT_CALIBRATION"
    calibration_source: str

    @property
    def is_bounded(self) -> bool:
        return self.status == "OK" and math.isfinite(self.spread_lower_bps) and math.isfinite(self.spread_upper_bps)

    @property
    def width_bps(self) -> float | None:
        if not self.is_bounded:
            return None
        return self.spread_upper_bps - self.spread_lower_bps


def finite_sample_quantile(scores: np.ndarray, alpha: float) -> float | None:
    """Compute exact finite-sample conformal quantile at rank k = ceil((n+1)*(1-alpha)).

    Returns None if k > n (insufficient calibration sample size).
    """
    n = len(scores)
    if n == 0 or not (0.0 < alpha < 1.0):
        return None
    k = math.ceil((n + 1) * (1.0 - alpha))
    if k > n or k < 1:
        return None
    sorted_scores = np.sort(scores)
    return float(sorted_scores[k - 1])


def spread_bounds_to_price_bounds(
    bond: BondSpec,
    curve: ZeroCurve,
    settlement_date: date,
    point_spread_bps: float,
    spread_lower_bps: float,
    spread_upper_bps: float,
) -> tuple[float, float | None, float | None]:
    """Convert spread bounds to clean price bounds (order reverses).

    Never passes infinite spreads to price_from_spread.
    """
    point_price = price_from_spread(bond, curve, settlement_date, point_spread_bps).clean_price
    if not math.isfinite(spread_lower_bps) or not math.isfinite(spread_upper_bps):
        return point_price, None, None

    # Clamp to pricer's valid continuous-spread domain if interval is extremely wide
    lo_clamped = max(spread_lower_bps, SPREAD_BRACKET_MIN_BPS)
    hi_clamped = min(spread_upper_bps, SPREAD_BRACKET_MAX_BPS)
    price_from_hi_spread = price_from_spread(bond, curve, settlement_date, hi_clamped).clean_price
    price_from_lo_spread = price_from_spread(bond, curve, settlement_date, lo_clamped).clean_price
    return point_price, min(price_from_hi_spread, price_from_lo_spread), max(price_from_hi_spread, price_from_lo_spread)


class SigmaEstimator:
    """Fits sigma(x) on train out-of-fold residuals and estimates staleness coefficient >= 0."""

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self.model: HistGradientBoostingRegressor | None = None
        self.staleness_coef: float = 0.0
        self.fallback_sigma: float = 20.0
        self.is_fitted: bool = False

    def fit(self, train_solved_trades: pd.DataFrame, bonds_df: pd.DataFrame) -> SigmaEstimator:
        """Fit sigma(x) and staleness coefficient using time-ordered out-of-fold train residuals."""
        if train_solved_trades.empty:
            self.is_fitted = True
            return self

        bonds_meta = {
            str(r.bond_id): (float(r.coupon_rate), str(r.bond_type), str(r.day_count))
            for r in bonds_df.itertuples(index=False)
        }
        unique_dates = sorted(train_solved_trades["trade_date"].unique())
        n_folds = 4
        fold_edges = np.linspace(0, len(unique_dates), n_folds + 1, dtype=int)

        oof_X_list: list[np.ndarray] = []
        oof_abs_res_list: list[np.ndarray] = []
        oof_days_list: list[np.ndarray] = []

        # Expanding time-ordered out-of-fold residuals: fold f is predicted by model trained on folds < f.
        for f in range(1, n_folds):
            fit_end_date = unique_dates[fold_edges[f]]
            val_end_date = unique_dates[fold_edges[f + 1]] if f + 1 < n_folds else None

            fit_df = train_solved_trades[train_solved_trades["trade_date"] < fit_end_date].reset_index(drop=True)
            if val_end_date is not None:
                val_df = train_solved_trades[
                    (train_solved_trades["trade_date"] >= fit_end_date)
                    & (train_solved_trades["trade_date"] < val_end_date)
                ].reset_index(drop=True)
            else:
                val_df = train_solved_trades[train_solved_trades["trade_date"] >= fit_end_date].reset_index(drop=True)

            if fit_df.empty or val_df.empty:
                continue

            fold_model = MonotonicSpreadModel(seed=self.seed).fit(fit_df, bonds_df, tune=False)
            history = TradeHistoryIndex(train_solved_trades)

            val_queries = [
                BondQuery(
                    bond_id=str(r.bond_id),
                    as_of_date=r.trade_date,
                    rating=VALID_RATINGS[int(r.rating_idx)],
                    sector=str(r.sector),
                    tenor_years=float(r.tenor_years),
                    coupon_rate=bonds_meta[str(r.bond_id)][0],
                    bond_type=bonds_meta[str(r.bond_id)][1],
                    day_count=bonds_meta[str(r.bond_id)][2],
                )
                for r in val_df.itertuples(index=False)
            ]
            preds, _, _, _, _, _ = fold_model.predict_batch(val_queries, history)
            y_val = val_df["observed_spread_bps"].to_numpy(dtype=np.float64)
            abs_res = np.abs(y_val - preds)

            mkt_cache: dict[date, float] = {}
            X_val_full = np.empty((len(val_queries), len(FEATURE_COLUMNS)), dtype=np.float64)
            for i, q in enumerate(val_queries):
                r_idx = VALID_RATINGS.index(q.rating)
                lx, _, _, _, _, _ = _build_ladder_features_for_query(q, fold_model.baseline, history, mkt_cache)
                X_val_full[i, :] = lx[r_idx, :]

            oof_X_list.append(X_val_full[:, SIGMA_FEATURE_INDICES])
            oof_abs_res_list.append(abs_res)
            oof_days_list.append(X_val_full[:, DAYS_SINCE_TRADE_IDX])

        if not oof_X_list:
            self.fallback_sigma = 20.0
            self.staleness_coef = 0.0
            self.is_fitted = True
            return self

        X_oof = np.vstack(oof_X_list)
        res_oof = np.concatenate(oof_abs_res_list)
        days_oof = np.concatenate(oof_days_list)

        self.fallback_sigma = max(SIGMA_FLOOR_BPS, float(np.median(res_oof)))
        self.model = HistGradientBoostingRegressor(
            loss="absolute_error",
            early_stopping=False,
            random_state=self.seed,
            max_depth=3,
            learning_rate=0.05,
            min_samples_leaf=20,
            max_iter=100,
        )
        self.model.fit(X_oof, res_oof)

        raw_sigma = np.maximum(SIGMA_FLOOR_BPS, self.model.predict(X_oof))
        ratio = res_oof / raw_sigma
        log_days = np.log1p(np.maximum(0.0, days_oof))

        def loss_c(c: float) -> float:
            factor = 1.0 + c * log_days
            return float(np.mean(np.abs(ratio - factor)))

        opt = minimize_scalar(loss_c, bounds=(0.0, 0.5), method="bounded")
        self.staleness_coef = max(0.0, float(opt.x))
        self.is_fitted = True
        return self

    def staleness_factor(self, days_since_trade: float) -> float:
        """Non-decreasing staleness multiplier >= 1.0."""
        d = max(0.0, float(days_since_trade))
        return 1.0 + self.staleness_coef * math.log1p(d)

    def predict_sigma_from_full_features(self, X_full: np.ndarray) -> np.ndarray:
        """Predict sigma(x) * staleness_factor(days) from full feature matrix."""
        if not self.is_fitted:
            raise RuntimeError("SigmaEstimator must be fitted before calling predict")
        days = np.maximum(0.0, X_full[:, DAYS_SINCE_TRADE_IDX])
        factors = 1.0 + self.staleness_coef * np.log1p(days)
        if self.model is None:
            raw = np.full(len(X_full), self.fallback_sigma, dtype=np.float64)
        else:
            raw = np.maximum(SIGMA_FLOOR_BPS, self.model.predict(X_full[:, SIGMA_FEATURE_INDICES]))
        return raw * factors


class SplitConformalCalibrator:
    """Normalised split conformal calibrator by liquidity tier with explicit pooling fallback."""

    def __init__(self, sigma_estimator: SigmaEstimator) -> None:
        self.sigma_estimator = sigma_estimator
        self.scores_by_tier: dict[str, np.ndarray] = {}
        self.global_scores: np.ndarray = np.empty(0, dtype=np.float64)
        self.is_calibrated: bool = False

    def calibrate(
        self,
        cal_solved_trades: pd.DataFrame,
        bonds_df: pd.DataFrame,
        spread_model: MonotonicSpreadModel,
        history: TradeHistoryIndex,
        bond_liquidity: dict[str, str],
    ) -> SplitConformalCalibrator:
        """Compute normalised nonconformity scores on calibration data only."""
        if cal_solved_trades.empty:
            self.scores_by_tier = {}
            self.global_scores = np.empty(0, dtype=np.float64)
            self.is_calibrated = True
            return self

        bonds_meta = {
            str(r.bond_id): (float(r.coupon_rate), str(r.bond_type), str(r.day_count))
            for r in bonds_df.itertuples(index=False)
        }
        queries = [
            BondQuery(
                bond_id=str(r.bond_id),
                as_of_date=r.trade_date,
                rating=VALID_RATINGS[int(r.rating_idx)],
                sector=str(r.sector),
                tenor_years=float(r.tenor_years),
                coupon_rate=bonds_meta[str(r.bond_id)][0],
                bond_type=bonds_meta[str(r.bond_id)][1],
                day_count=bonds_meta[str(r.bond_id)][2],
            )
            for r in cal_solved_trades.itertuples(index=False)
        ]

        preds, _, _, _, _, _ = spread_model.predict_batch(queries, history)
        mkt_cache: dict[date, float] = {}
        X_cal = np.empty((len(queries), len(FEATURE_COLUMNS)), dtype=np.float64)
        for i, q in enumerate(queries):
            r_idx = VALID_RATINGS.index(q.rating)
            lx, _, _, _, _, _ = _build_ladder_features_for_query(q, spread_model.baseline, history, mkt_cache)
            X_cal[i, :] = lx[r_idx, :]

        sigmas = self.sigma_estimator.predict_sigma_from_full_features(X_cal)
        actuals = cal_solved_trades["observed_spread_bps"].to_numpy(dtype=np.float64)
        scores = np.abs(actuals - preds) / sigmas

        tiers = np.array([bond_liquidity.get(str(bid), "illiquid") for bid in cal_solved_trades["bond_id"]])
        self.scores_by_tier = {
            t: scores[tiers == t] for t in ("liquid", "semi_liquid", "illiquid")
        }
        self.global_scores = scores
        self.is_calibrated = True
        return self

    def quantile_for_tier(self, tier: str, alpha: float) -> tuple[float | None, str]:
        """Return (finite-sample quantile, calibration_source) with hierarchical pooling."""
        if not self.is_calibrated:
            raise RuntimeError("SplitConformalCalibrator must be calibrated first")

        tier_scores = self.scores_by_tier.get(tier, np.empty(0, dtype=np.float64))
        q = finite_sample_quantile(tier_scores, alpha)
        if q is not None:
            return q, f"tier:{tier}(n={len(tier_scores)})"

        if tier in ("illiquid", "semi_liquid"):
            pooled_si = np.concatenate([
                self.scores_by_tier.get("semi_liquid", np.empty(0)),
                self.scores_by_tier.get("illiquid", np.empty(0)),
            ])
            q = finite_sample_quantile(pooled_si, alpha)
            if q is not None:
                return q, f"pooled:semi_liquid+illiquid(n={len(pooled_si)})"

        q = finite_sample_quantile(self.global_scores, alpha)
        if q is not None:
            return q, f"pooled:global(n={len(self.global_scores)})"

        return None, f"INSUFFICIENT_CALIBRATION(n={len(self.global_scores)})"

    def nested_quantiles_for_tier(
        self,
        tier: str,
        alphas: tuple[float, ...] = (0.20, 0.10, 0.05),
    ) -> list[tuple[float | None, str]]:
        """Return nested quantiles for (80%, 90%, 95%) ensuring q(80) <= q(90) <= q(95)."""
        raw = [self.quantile_for_tier(tier, a) for a in alphas]
        nested: list[tuple[float | None, str]] = []
        running_max: float | None = 0.0
        for q, src in raw:
            if q is None or running_max is None:
                running_max = None
                nested.append((None, src))
            else:
                running_max = max(running_max, q)
                nested.append((running_max, src))
        return nested


class AdaptiveConformalUpdater:
    """Gibbs & Candes (2021) adaptive conformal inference with strict nesting and clipping."""

    def __init__(
        self,
        levels: tuple[float, ...] = COVERAGE_LEVELS,
        gamma: float = 0.02,
        alpha_min: float = 0.005,
        alpha_max: float = 0.50,
    ) -> None:
        self.levels = levels
        self.target_alphas = tuple(round(1.0 - lvl, 6) for lvl in levels)
        self.gamma = gamma
        self.alpha_min = alpha_min
        self.alpha_max = alpha_max
        self.current_alphas = list(self.target_alphas)

    def current_nested_quantiles(
        self,
        calibrator: SplitConformalCalibrator,
        tier: str,
    ) -> list[tuple[float | None, str]]:
        """Compute nested quantiles using current alpha_t for (80%, 90%, 95%)."""
        return calibrator.nested_quantiles_for_tier(tier, tuple(self.current_alphas))

    def update(self, level_idx: int, miscovered: bool) -> float:
        """Update alpha_t after an observed trade outcome: alpha_{t+1} = clip(alpha_t + gamma*(alpha - err_t))."""
        err = 1.0 if miscovered else 0.0
        target_a = self.target_alphas[level_idx]
        next_a = self.current_alphas[level_idx] + self.gamma * (target_a - err)
        next_a = min(max(next_a, self.alpha_min), self.alpha_max)
        self.current_alphas[level_idx] = next_a
        return next_a
