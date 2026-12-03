"""Monotonic gradient-boosted spread model with train-only date-split tuning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from trustprice.data.schema import RATING_TO_INT, VALID_RATINGS
from trustprice.models.baseline import (
    N_RATINGS,
    BaselinePrediction,
    MatrixBaselineModel,
    project_monotonic_ladder,
)
from trustprice.models.features import (
    BOND_TYPE_TO_INT,
    DAY_COUNT_TO_INT,
    FEATURE_COLUMNS,
    SECTOR_TO_INT,
    TradeHistoryIndex,
)


@dataclass(frozen=True)
class BondQuery:
    """Point-in-time observable attributes of a bond on a valuation date."""

    bond_id: str
    as_of_date: date
    rating: str
    sector: str
    tenor_years: float
    coupon_rate: float
    bond_type: str
    day_count: str


@dataclass(frozen=True)
class SpreadPrediction:
    """Combined baseline + ML spread prediction with isotonic diagnostics."""

    ml_spread_bps: float
    ml_raw_spread_bps: float
    ml_isotonic_changed: bool
    baseline: BaselinePrediction


def _build_ladder_features_for_query(
    query: BondQuery,
    baseline_model: MatrixBaselineModel,
    history: TradeHistoryIndex,
    market_median_cache: dict[date, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool, np.ndarray, np.ndarray]:
    """Build (6, n_features) matrix across ratings AAA..B for one query."""
    mono_base, raw_base, base_changed, eff_counts, iqrs = baseline_model.predict_ladder(
        history, query.as_of_date, query.sector, query.tenor_years
    )

    own_last, days_since = history.own_last_trade(query.bond_id, query.as_of_date)
    has_own = 1.0 if own_last is not None else 0.0

    mkt_med = market_median_cache.get(query.as_of_date)
    if mkt_med is None:
        mkt_med = history.recent_market_median_spread(
            query.as_of_date, lookback_days=20, fallback_median=baseline_model.global_median_bps
        )
        market_median_cache[query.as_of_date] = mkt_med

    sqrt_t = math.sqrt(max(query.tenor_years, 0.0))
    log_t = math.log1p(max(query.tenor_years, 0.0))
    btype_idx = float(BOND_TYPE_TO_INT.get(query.bond_type, 0))
    dc_idx = float(DAY_COUNT_TO_INT.get(query.day_count, 0))
    sec_idx = float(SECTOR_TO_INT.get(query.sector, -1))

    rows = np.empty((N_RATINGS, len(FEATURE_COLUMNS)), dtype=np.float64)
    for r_idx in range(N_RATINGS):
        base_sp = float(mono_base[r_idx])
        own_sp = float(own_last) if own_last is not None else base_sp
        own_diff = own_sp - base_sp
        rows[r_idx, 0] = float(r_idx)
        rows[r_idx, 1] = float(query.tenor_years)
        rows[r_idx, 2] = sqrt_t
        rows[r_idx, 3] = log_t
        rows[r_idx, 4] = float(query.coupon_rate)
        rows[r_idx, 5] = btype_idx
        rows[r_idx, 6] = dc_idx
        rows[r_idx, 7] = sec_idx
        rows[r_idx, 8] = base_sp
        rows[r_idx, 9] = float(eff_counts[r_idx])
        rows[r_idx, 10] = float(iqrs[r_idx])
        rows[r_idx, 11] = has_own
        rows[r_idx, 12] = own_sp
        rows[r_idx, 13] = own_diff
        rows[r_idx, 14] = float(days_since)
        rows[r_idx, 15] = float(mkt_med)

    return rows, mono_base, raw_base, base_changed, eff_counts, iqrs


def _build_training_matrix(
    solved_trades: pd.DataFrame,
    bonds_meta: dict[str, tuple[float, str, str]],
    baseline_model: MatrixBaselineModel,
    history: TradeHistoryIndex,
) -> tuple[np.ndarray, np.ndarray]:
    """Build single-row feature matrix X and target y for training."""
    n = len(solved_trades)
    X = np.empty((n, len(FEATURE_COLUMNS)), dtype=np.float64)
    y = solved_trades["observed_spread_bps"].to_numpy(dtype=np.float64)
    mkt_cache: dict[date, float] = {}

    for i, tr in enumerate(solved_trades.itertuples(index=False)):
        bid = str(tr.bond_id)
        coupon, btype, dc = bonds_meta[bid]
        r_idx = int(tr.rating_idx)
        q = BondQuery(
            bond_id=bid,
            as_of_date=tr.trade_date,
            rating=VALID_RATINGS[r_idx],
            sector=str(tr.sector),
            tenor_years=float(tr.tenor_years),
            coupon_rate=coupon,
            bond_type=btype,
            day_count=dc,
        )
        ladder_X, _, _, _, _, _ = _build_ladder_features_for_query(q, baseline_model, history, mkt_cache)
        X[i, :] = ladder_X[r_idx, :]

    return X, y


class MonotonicSpreadModel:
    """HistGradientBoostingRegressor with train-only date-split tuning and isotonic rating projection."""

    HYPERPARAM_GRID: tuple[dict[str, float | int], ...] = (
        {"max_depth": 3, "learning_rate": 0.05, "min_samples_leaf": 15, "max_iter": 150},
        {"max_depth": 3, "learning_rate": 0.10, "min_samples_leaf": 20, "max_iter": 150},
        {"max_depth": 5, "learning_rate": 0.05, "min_samples_leaf": 20, "max_iter": 150},
        {"max_depth": 5, "learning_rate": 0.10, "min_samples_leaf": 30, "max_iter": 150},
    )

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self.baseline = MatrixBaselineModel()
        self.best_params: dict[str, float | int] = dict(self.HYPERPARAM_GRID[0])
        self.model: HistGradientBoostingRegressor | None = None
        self.is_fitted = False

    def fit(
        self,
        train_solved_trades: pd.DataFrame,
        bonds_df: pd.DataFrame,
        *,
        tune: bool = True,
    ) -> MonotonicSpreadModel:
        """Tune hyperparameters on a 75/25 date-ordered split inside train, then refit on full train."""
        if train_solved_trades.empty:
            raise ValueError("Cannot fit MonotonicSpreadModel on empty training trades")

        bonds_meta = {
            str(r.bond_id): (float(r.coupon_rate), str(r.bond_type), str(r.day_count))
            for r in bonds_df.itertuples(index=False)
        }

        unique_dates = sorted(train_solved_trades["trade_date"].unique())
        if tune and len(unique_dates) >= 8:
            split_idx = max(1, int(0.75 * len(unique_dates)))
            val_start = unique_dates[split_idx]
            fit_df = train_solved_trades[train_solved_trades["trade_date"] < val_start].reset_index(drop=True)
            val_df = train_solved_trades[train_solved_trades["trade_date"] >= val_start].reset_index(drop=True)

            val_baseline = MatrixBaselineModel().fit(fit_df)
            full_train_history = TradeHistoryIndex(train_solved_trades)

            X_fit, y_fit = _build_training_matrix(fit_df, bonds_meta, val_baseline, full_train_history)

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
            y_val = val_df["observed_spread_bps"].to_numpy(dtype=np.float64)

            best_mae = float("inf")
            best_cfg = dict(self.HYPERPARAM_GRID[0])
            for cfg in self.HYPERPARAM_GRID:
                candidate = HistGradientBoostingRegressor(
                    loss="absolute_error",
                    early_stopping=False,
                    random_state=self.seed,
                    max_depth=int(cfg["max_depth"]),
                    learning_rate=float(cfg["learning_rate"]),
                    min_samples_leaf=int(cfg["min_samples_leaf"]),
                    max_iter=int(cfg["max_iter"]),
                )
                candidate.fit(X_fit, y_fit)
                preds, _, _, _, _, _ = self._predict_batch_with_components(
                    val_queries, val_baseline, candidate, full_train_history
                )
                mae = float(np.mean(np.abs(preds - y_val)))
                if mae < best_mae:
                    best_mae = mae
                    best_cfg = dict(cfg)
            self.best_params = best_cfg

        # Refit on full train
        self.baseline = MatrixBaselineModel().fit(train_solved_trades)
        full_history = TradeHistoryIndex(train_solved_trades)
        X_full, y_full = _build_training_matrix(train_solved_trades, bonds_meta, self.baseline, full_history)

        self.model = HistGradientBoostingRegressor(
            loss="absolute_error",
            early_stopping=False,
            random_state=self.seed,
            max_depth=int(self.best_params["max_depth"]),
            learning_rate=float(self.best_params["learning_rate"]),
            min_samples_leaf=int(self.best_params["min_samples_leaf"]),
            max_iter=int(self.best_params["max_iter"]),
        )
        self.model.fit(X_full, y_full)
        self.is_fitted = True
        return self

    @staticmethod
    def _predict_batch_with_components(
        queries: list[BondQuery],
        baseline_model: MatrixBaselineModel,
        hgb_model: HistGradientBoostingRegressor,
        history: TradeHistoryIndex,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Batch-predict monotonic ML and baseline spreads across queries."""
        n = len(queries)
        if n == 0:
            empty_f = np.empty(0, dtype=np.float64)
            empty_b = np.empty(0, dtype=bool)
            return empty_f, empty_f, empty_b, empty_f, empty_f, empty_b

        mkt_cache: dict[date, float] = {}
        X_all = np.empty((n * N_RATINGS, len(FEATURE_COLUMNS)), dtype=np.float64)
        base_mono_arr = np.empty(n, dtype=np.float64)
        base_raw_arr = np.empty(n, dtype=np.float64)
        base_changed_arr = np.empty(n, dtype=bool)
        rating_indices = np.empty(n, dtype=np.int64)

        for i, q in enumerate(queries):
            r_idx = RATING_TO_INT[q.rating]
            rating_indices[i] = r_idx
            ladder_X, mono_b, raw_b, chg_b, _, _ = _build_ladder_features_for_query(
                q, baseline_model, history, mkt_cache
            )
            X_all[i * N_RATINGS : (i + 1) * N_RATINGS, :] = ladder_X
            base_mono_arr[i] = float(mono_b[r_idx])
            base_raw_arr[i] = float(raw_b[r_idx])
            base_changed_arr[i] = chg_b

        raw_ladders = hgb_model.predict(X_all).reshape(n, N_RATINGS)
        ml_mono = np.empty(n, dtype=np.float64)
        ml_raw = np.empty(n, dtype=np.float64)
        ml_changed = np.empty(n, dtype=bool)

        for i in range(n):
            r_idx = rating_indices[i]
            raw_l = raw_ladders[i]
            mono_l, chg = project_monotonic_ladder(raw_l)
            ml_mono[i] = float(mono_l[r_idx])
            ml_raw[i] = float(raw_l[r_idx])
            ml_changed[i] = chg

        return ml_mono, ml_raw, ml_changed, base_mono_arr, base_raw_arr, base_changed_arr

    def predict_batch(
        self,
        queries: list[BondQuery],
        history: TradeHistoryIndex,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Predict monotonic ML and baseline spreads for a batch of queries."""
        if not self.is_fitted or self.model is None:
            raise RuntimeError("MonotonicSpreadModel must be fitted before calling predict_batch")
        return self._predict_batch_with_components(queries, self.baseline, self.model, history)

    def predict(self, query: BondQuery, history: TradeHistoryIndex) -> SpreadPrediction:
        """Predict monotonic ML spread and baseline spread with top comparables for one query."""
        if not self.is_fitted or self.model is None:
            raise RuntimeError("MonotonicSpreadModel must be fitted before calling predict")

        r_idx = RATING_TO_INT[query.rating]
        base_pred = self.baseline.predict(
            history, query.as_of_date, r_idx, query.sector, query.tenor_years
        )
        mkt_cache: dict[date, float] = {}
        ladder_X, _, _, _, _, _ = _build_ladder_features_for_query(
            query, self.baseline, history, mkt_cache
        )
        raw_ladder = self.model.predict(ladder_X)
        mono_ladder, ml_changed = project_monotonic_ladder(raw_ladder)

        return SpreadPrediction(
            ml_spread_bps=float(mono_ladder[r_idx]),
            ml_raw_spread_bps=float(raw_ladder[r_idx]),
            ml_isotonic_changed=ml_changed,
            baseline=base_pred,
        )
