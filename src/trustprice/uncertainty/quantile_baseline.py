"""Uncalibrated quantile regression baseline for comparison against conformal intervals."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from trustprice.models.features import FEATURE_COLUMNS, TradeHistoryIndex
from trustprice.models.ml_model import BondQuery, MatrixBaselineModel, _build_training_matrix
from trustprice.uncertainty.conformal import COVERAGE_LEVELS


class UncalibratedQuantileModel:
    """Uncalibrated HistGradientBoostingRegressor quantile intervals (train-only, sorted)."""

    def __init__(self, seed: int = 42, levels: tuple[float, ...] = COVERAGE_LEVELS) -> None:
        self.seed = seed
        self.levels = levels
        self.models: dict[float, HistGradientBoostingRegressor] = {}
        self.is_fitted: bool = False

    def fit(
        self,
        train_solved_trades: pd.DataFrame,
        bonds_df: pd.DataFrame,
        baseline: MatrixBaselineModel,
    ) -> UncalibratedQuantileModel:
        """Fit lower/upper quantile regressors on train data only."""
        bonds_meta = {
            str(r.bond_id): (float(r.coupon_rate), str(r.bond_type), str(r.day_count))
            for r in bonds_df.itertuples(index=False)
        }
        history = TradeHistoryIndex(train_solved_trades)
        X_train, y_train = _build_training_matrix(train_solved_trades, bonds_meta, baseline, history)

        quantiles = sorted({round((1.0 - lvl) / 2.0, 6) for lvl in self.levels} | {round(1.0 - (1.0 - lvl) / 2.0, 6) for lvl in self.levels})
        for q in quantiles:
            reg = HistGradientBoostingRegressor(
                loss="quantile",
                quantile=q,
                early_stopping=False,
                random_state=self.seed,
                max_depth=4,
                learning_rate=0.05,
                min_samples_leaf=20,
                max_iter=150,
            )
            reg.fit(X_train, y_train)
            self.models[q] = reg

        self.is_fitted = True
        return self

    def predict_intervals_batch(
        self,
        X_query: np.ndarray,
        point_preds: np.ndarray,
    ) -> dict[float, tuple[np.ndarray, np.ndarray]]:
        """Predict sorted non-crossing [lower, upper] bounds for each coverage level."""
        if not self.is_fitted:
            raise RuntimeError("UncalibratedQuantileModel must be fitted first")

        n = len(X_query)
        raw_preds = {q: reg.predict(X_query) for q, reg in self.models.items()}
        out: dict[float, tuple[np.ndarray, np.ndarray]] = {}

        # Sort bounds per row across levels so 80% <= 90% <= 95% and lower <= point <= upper
        lo_prev = point_preds.copy()
        hi_prev = point_preds.copy()
        for lvl in sorted(self.levels):
            q_lo = round((1.0 - lvl) / 2.0, 6)
            q_hi = round(1.0 - (1.0 - lvl) / 2.0, 6)
            lo_raw = raw_preds[q_lo]
            hi_raw = raw_preds[q_hi]
            lo_sorted = np.minimum(lo_raw, hi_raw)
            hi_sorted = np.maximum(lo_raw, hi_raw)
            lo_prev = np.minimum(lo_prev, lo_sorted)
            hi_prev = np.maximum(hi_prev, hi_sorted)
            out[lvl] = (lo_prev.copy(), hi_prev.copy())

        return out
