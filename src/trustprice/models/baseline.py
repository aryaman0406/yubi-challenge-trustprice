"""Comparable-bond matrix pricing baseline with rating-adjusted weighted median and monotonicity."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from trustprice.data.schema import VALID_RATINGS
from trustprice.models.features import SECTOR_TO_INT, TradeHistoryIndex

N_RATINGS = len(VALID_RATINGS)
_RATING_GRID = np.arange(N_RATINGS, dtype=np.float64)


def project_monotonic_ladder(raw_ladder: np.ndarray) -> tuple[np.ndarray, bool]:
    """Project a rating ladder to be non-decreasing via exact Pool Adjacent Violators (PAVA)."""
    # Mathematically identical to sklearn.isotonic.IsotonicRegression(increasing=True)
    blocks: list[list[float]] = [[float(v), 1.0] for v in raw_ladder]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0]:
            total_w = blocks[i][1] + blocks[i + 1][1]
            avg = (blocks[i][0] * blocks[i][1] + blocks[i + 1][0] * blocks[i + 1][1]) / total_w
            blocks[i] = [avg, total_w]
            blocks.pop(i + 1)
            if i > 0:
                i -= 1
        else:
            i += 1

    projected = np.empty(len(raw_ladder), dtype=np.float64)
    pos = 0
    for val, cnt in blocks:
        k = int(cnt)
        projected[pos : pos + k] = val
        pos += k
    changed = bool(np.any(np.abs(projected - raw_ladder) > 1e-9))
    return projected, changed


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Compute weighted quantile q in [0, 1] robustly."""
    if len(values) == 0:
        raise ValueError("Cannot compute weighted quantile of empty array")
    if len(values) == 1:
        return float(values[0])
    order = np.argsort(values)
    v_sorted = values[order]
    w_sorted = weights[order]
    cum_w = np.cumsum(w_sorted)
    total_w = cum_w[-1]
    if total_w <= 0.0:
        return float(np.median(values))
    cutoff = q * total_w
    idx = int(np.searchsorted(cum_w, cutoff, side="left"))
    idx = min(max(idx, 0), len(v_sorted) - 1)
    return float(v_sorted[idx])


@dataclass(frozen=True)
class ComparableRecord:
    """Single comparable trade used in matrix pricing."""

    bond_id: str
    trade_date: date
    observed_spread_bps: float
    adjusted_spread_bps: float
    weight: float


@dataclass(frozen=True)
class BaselinePrediction:
    """Output of comparable-bond matrix pricer."""

    spread_bps: float
    raw_spread_bps: float
    isotonic_changed: bool
    effective_comp_count: float
    comp_spread_iqr: float
    top_comparables: tuple[ComparableRecord, ...]


class MatrixBaselineModel:
    """Rating-adjusted comparable-bond matrix pricer."""

    def __init__(
        self,
        rating_scale: float = 1.2,
        sector_mismatch_weight: float = 0.35,
        tenor_scale: float = 2.5,
        recency_half_life_days: float = 60.0,
        top_k: int = 5,
    ) -> None:
        self.rating_scale = rating_scale
        self.sector_mismatch_weight = sector_mismatch_weight
        self.tenor_scale = tenor_scale
        self.recency_half_life_days = recency_half_life_days
        self.top_k = top_k
        self.rating_prior_bps: np.ndarray = np.linspace(40.0, 300.0, N_RATINGS)
        self.global_median_bps: float = 150.0
        self.is_fitted: bool = False

    def fit(self, train_solved_trades: pd.DataFrame) -> MatrixBaselineModel:
        """Learn the non-decreasing train-only rating ladder."""
        if train_solved_trades.empty:
            self.rating_prior_bps = np.linspace(40.0, 300.0, N_RATINGS)
            self.global_median_bps = 150.0
            self.is_fitted = True
            return self

        self.global_median_bps = float(train_solved_trades["observed_spread_bps"].median())
        raw_medians = np.full(N_RATINGS, np.nan, dtype=np.float64)
        for r_idx in range(N_RATINGS):
            sub = train_solved_trades.loc[
                train_solved_trades["rating_idx"] == r_idx, "observed_spread_bps"
            ]
            if not sub.empty:
                raw_medians[r_idx] = float(sub.median())

        # Fill any missing rating levels by linear interpolation across observed ratings
        valid_mask = ~np.isnan(raw_medians)
        if not np.any(valid_mask):
            raw_medians[:] = self.global_median_bps
        elif not np.all(valid_mask):
            raw_medians = np.interp(_RATING_GRID, _RATING_GRID[valid_mask], raw_medians[valid_mask])

        self.rating_prior_bps, _ = project_monotonic_ladder(raw_medians)
        self.is_fitted = True
        return self

    def _base_weights(
        self,
        history: TradeHistoryIndex,
        as_of_date: date,
        sector_idx: int,
        tenor_years: float,
    ) -> tuple[int, np.ndarray]:
        """Compute rating-independent comparable weights once per (as_of_date, sector, tenor)."""
        end = history.cutoff_index(as_of_date)
        if end == 0:
            return 0, np.empty(0, dtype=np.float64)
        w_sector = np.where(
            history.sector_idx[:end] == sector_idx, 1.0, self.sector_mismatch_weight
        )
        w_tenor = np.exp(-np.abs(history.tenor_years[:end] - tenor_years) / self.tenor_scale)
        days_ago = np.maximum(1, as_of_date.toordinal() - history.trade_day_ordinals[:end])
        w_recency = np.exp(-days_ago / self.recency_half_life_days)
        return end, w_sector * w_tenor * w_recency

    def _raw_for_rating(
        self,
        history: TradeHistoryIndex,
        as_of_date: date,
        rating_idx: int,
        sector_idx: int,
        tenor_years: float,
        precomputed: tuple[int, np.ndarray] | None = None,
    ) -> tuple[float, float, float, np.ndarray, np.ndarray, np.ndarray, int]:
        """Compute raw weighted-median spread and weights for a single rating."""
        if precomputed is None:
            end, w_base = self._base_weights(history, as_of_date, sector_idx, tenor_years)
        else:
            end, w_base = precomputed

        if end == 0:
            prior = float(self.rating_prior_bps[rating_idx])
            return prior, 0.0, 0.0, np.empty(0), np.empty(0), np.empty(0), 0

        r_diffs = np.abs(history.rating_idx[:end] - rating_idx)
        weights = np.exp(-r_diffs / self.rating_scale) * w_base

        total_w = float(np.sum(weights))
        if total_w <= 1e-12:
            prior = float(self.rating_prior_bps[rating_idx])
            return prior, 0.0, 0.0, np.empty(0), np.empty(0), np.empty(0), end

        sum_w2 = float(np.sum(weights ** 2))
        eff_n = (total_w ** 2) / sum_w2 if sum_w2 > 0.0 else 0.0

        adj_spreads = history.spreads[:end] + (
            self.rating_prior_bps[rating_idx] - self.rating_prior_bps[history.rating_idx[:end]]
        )
        pred = weighted_quantile(adj_spreads, weights, 0.5)
        q25 = weighted_quantile(adj_spreads, weights, 0.25)
        q75 = weighted_quantile(adj_spreads, weights, 0.75)
        iqr = max(0.0, q75 - q25)
        return pred, eff_n, iqr, weights, adj_spreads, history.spreads[:end], end

    def predict_ladder(
        self,
        history: TradeHistoryIndex,
        as_of_date: date,
        sector: str,
        tenor_years: float,
    ) -> tuple[np.ndarray, np.ndarray, bool, np.ndarray, np.ndarray]:
        """Predict monotonic spreads across all 6 ratings (AAA..B) and per-rating metadata."""
        sector_idx = SECTOR_TO_INT.get(sector, -1)
        end, w_base = self._base_weights(history, as_of_date, sector_idx, tenor_years)
        raw_ladder = np.empty(N_RATINGS, dtype=np.float64)
        eff_counts = np.empty(N_RATINGS, dtype=np.float64)
        iqrs = np.empty(N_RATINGS, dtype=np.float64)

        if end == 0:
            raw_ladder[:] = self.rating_prior_bps
            eff_counts[:] = 0.0
            iqrs[:] = 0.0
            mono_ladder, changed = project_monotonic_ladder(raw_ladder)
            return mono_ladder, raw_ladder, changed, eff_counts, iqrs

        # Base rating-adjusted spreads are independent of target rating, so sort once per query.
        base_adj = history.spreads[:end] - self.rating_prior_bps[history.rating_idx[:end]]
        order = np.argsort(base_adj)
        v_sorted = base_adj[order]
        w_base_sorted = w_base[order]
        r_sorted = history.rating_idx[:end][order]

        for r_idx in range(N_RATINGS):
            weights = np.exp(-np.abs(r_sorted - r_idx) / self.rating_scale) * w_base_sorted
            cum_w = np.cumsum(weights)
            total_w = float(cum_w[-1])
            if total_w <= 1e-12:
                raw_ladder[r_idx] = float(self.rating_prior_bps[r_idx])
                eff_counts[r_idx] = 0.0
                iqrs[r_idx] = 0.0
                continue

            sum_w2 = float(np.sum(weights ** 2))
            eff_counts[r_idx] = (total_w ** 2) / sum_w2 if sum_w2 > 0.0 else 0.0
            q_idx = np.searchsorted(cum_w, np.array([0.25, 0.5, 0.75]) * total_w, side="left")
            q_idx = np.clip(q_idx, 0, len(v_sorted) - 1)
            q25, q50, q75 = v_sorted[q_idx]
            raw_ladder[r_idx] = float(q50 + self.rating_prior_bps[r_idx])
            iqrs[r_idx] = max(0.0, float(q75 - q25))

        mono_ladder, changed = project_monotonic_ladder(raw_ladder)
        return mono_ladder, raw_ladder, changed, eff_counts, iqrs

    def predict(
        self,
        history: TradeHistoryIndex,
        as_of_date: date,
        rating_idx: int,
        sector: str,
        tenor_years: float,
    ) -> BaselinePrediction:
        """Predict rating-monotonic spread and return top comparables."""
        mono_ladder, raw_ladder, changed, eff_counts, iqrs = self.predict_ladder(
            history, as_of_date, sector, tenor_years
        )
        sector_idx = SECTOR_TO_INT.get(sector, -1)
        _, eff_n, iqr, weights, adj_spreads, raw_spreads, end = self._raw_for_rating(
            history, as_of_date, rating_idx, sector_idx, tenor_years
        )

        top_comps: list[ComparableRecord] = []
        if len(weights) > 0:
            k = min(self.top_k, len(weights))
            top_idx = np.argpartition(weights, -k)[-k:]
            top_idx = top_idx[np.argsort(weights[top_idx])[::-1]]
            for idx in top_idx:
                if weights[idx] > 0.0:
                    top_comps.append(
                        ComparableRecord(
                            bond_id=str(history.bond_ids[idx]),
                            trade_date=history.dates[idx],
                            observed_spread_bps=float(raw_spreads[idx]),
                            adjusted_spread_bps=float(adj_spreads[idx]),
                            weight=float(weights[idx]),
                        )
                    )

        return BaselinePrediction(
            spread_bps=float(mono_ladder[rating_idx]),
            raw_spread_bps=float(raw_ladder[rating_idx]),
            isotonic_changed=changed,
            effective_comp_count=float(eff_counts[rating_idx]),
            comp_spread_iqr=float(iqrs[rating_idx]),
            top_comparables=tuple(top_comps),
        )
