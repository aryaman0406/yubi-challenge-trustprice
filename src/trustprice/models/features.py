"""Observed trade spread solver and strictly point-in-time feature builder."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from trustprice.bonds.curve import ZeroCurve
from trustprice.bonds.daycount import DayCountConvention
from trustprice.bonds.pricing import spread_from_price
from trustprice.bonds.schedule import BondSpec, BondType
from trustprice.data.schema import RATING_TO_INT, VALID_RATINGS, VALID_SECTORS, MarketDataset

SECTOR_TO_INT: dict[str, int] = {s: i for i, s in enumerate(VALID_SECTORS)}
BOND_TYPE_TO_INT: dict[str, int] = {"fixed": 0, "zero": 1, "amortising": 2}
DAY_COUNT_TO_INT: dict[str, int] = {
    DayCountConvention.ACT_365F.value: 0,
    DayCountConvention.THIRTY_360.value: 1,
    DayCountConvention.ACT_ACT_ISDA.value: 2,
}

MAX_MISSING_DAYS_SINCE_TRADE = 365.0


@dataclass(frozen=True)
class SolvedTradesResult:
    """Observed trade spreads solved from clean prices, plus solver failure count."""

    trades: pd.DataFrame
    failed_count: int


def build_bond_specs(bonds_df: pd.DataFrame) -> dict[str, BondSpec]:
    """Convert observable bonds DataFrame into BondSpec objects."""
    specs: dict[str, BondSpec] = {}
    for row in bonds_df.itertuples(index=False):
        specs[str(row.bond_id)] = BondSpec(
            bond_id=str(row.bond_id),
            bond_type=BondType(str(row.bond_type)),
            issue_date=row.issue_date,
            maturity_date=row.maturity_date,
            coupon_rate=float(row.coupon_rate),
            frequency=int(row.frequency),
            day_count=DayCountConvention(str(row.day_count)),
            face_value=float(row.face_value),
        )
    return specs


def build_daily_curves(curves_df: pd.DataFrame) -> dict[date, ZeroCurve]:
    """Build ZeroCurve per curve_date from observable curves DataFrame."""
    curves: dict[date, ZeroCurve] = {}
    if curves_df.empty:
        return curves
    for c_date, grp in curves_df.groupby("curve_date", sort=True):
        grp_sorted = grp.sort_values("tenor_years")
        curves[c_date] = ZeroCurve(
            tenors_years=tuple(float(t) for t in grp_sorted["tenor_years"]),
            zero_rates=tuple(float(r) for r in grp_sorted["zero_rate"]),
        )
    return curves


def build_rating_timeline(rating_events_df: pd.DataFrame) -> dict[str, list[tuple[date, str]]]:
    """Index rating announcements chronologically per bond_id."""
    timeline: dict[str, list[tuple[date, str]]] = {}
    if rating_events_df.empty:
        return timeline
    for row in rating_events_df.itertuples(index=False):
        timeline.setdefault(str(row.bond_id), []).append((row.announced_date, str(row.new_rating)))
    for bid in timeline:
        timeline[bid].sort(key=lambda x: x[0])
    return timeline


def point_in_time_rating(
    bond_id: str,
    as_of_date: date,
    initial_rating: str,
    timeline: dict[str, list[tuple[date, str]]],
) -> str:
    """Return rating using only events announced on or before as_of_date."""
    rating = initial_rating
    for ann_dt, new_r in timeline.get(bond_id, ()):
        if ann_dt <= as_of_date:
            rating = new_r
        else:
            break
    return rating


def solve_observed_trade_spreads(
    dataset: MarketDataset,
    bond_specs: dict[str, BondSpec] | None = None,
    daily_curves: dict[date, ZeroCurve] | None = None,
    rating_timeline: dict[str, list[tuple[date, str]]] | None = None,
) -> SolvedTradesResult:
    """Solve observed spread (bps) from each trade's clean_price without touching evaluation_truth."""
    if bond_specs is None:
        bond_specs = build_bond_specs(dataset.bonds)
    if daily_curves is None:
        daily_curves = build_daily_curves(dataset.curves)
    if rating_timeline is None:
        rating_timeline = build_rating_timeline(dataset.rating_events)

    bond_meta = {
        str(r.bond_id): (str(r.sector), str(r.issuer_id), str(r.rating))
        for r in dataset.bonds.itertuples(index=False)
    }

    rows: list[dict[str, object]] = []
    failed_count = 0

    for tr in dataset.trades.itertuples(index=False):
        bid = str(tr.bond_id)
        t_date: date = tr.trade_date
        spec = bond_specs.get(bid)
        curve = daily_curves.get(t_date)
        if spec is None or curve is None:
            failed_count += 1
            continue

        try:
            obs_spread = spread_from_price(spec, curve, t_date, float(tr.clean_price))
        except ValueError:
            failed_count += 1
            continue

        sector, issuer_id, init_rating = bond_meta[bid]
        pit_rating = point_in_time_rating(bid, t_date, init_rating, rating_timeline)
        tenor_years = (spec.maturity_date - t_date).days / 365.0
        rows.append(
            {
                "trade_id": str(tr.trade_id),
                "bond_id": bid,
                "trade_date": t_date,
                "clean_price": float(tr.clean_price),
                "volume": float(tr.volume),
                "observed_spread_bps": obs_spread,
                "rating": pit_rating,
                "rating_idx": RATING_TO_INT[pit_rating],
                "sector": sector,
                "issuer_id": issuer_id,
                "tenor_years": tenor_years,
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["trade_date", "trade_id"]).reset_index(drop=True)
    return SolvedTradesResult(trades=df, failed_count=failed_count)


class TradeHistoryIndex:
    """Fast strictly-past (< as_of_date) trade index for comparables and own-bond history."""

    def __init__(self, solved_trades_df: pd.DataFrame) -> None:
        if solved_trades_df.empty:
            self.dates: list[date] = []
            self.trade_day_ordinals = np.empty(0, dtype=np.int64)
            self.bond_ids = np.empty(0, dtype=object)
            self.rating_idx = np.empty(0, dtype=np.int64)
            self.sector_idx = np.empty(0, dtype=np.int64)
            self.tenor_years = np.empty(0, dtype=np.float64)
            self.spreads = np.empty(0, dtype=np.float64)
            self.by_bond: dict[str, tuple[list[date], list[float]]] = {}
            return

        df = solved_trades_df.sort_values("trade_date").reset_index(drop=True)
        self.dates = df["trade_date"].tolist()
        self.trade_day_ordinals = np.array([d.toordinal() for d in self.dates], dtype=np.int64)
        self.bond_ids = df["bond_id"].to_numpy(dtype=object)
        self.rating_idx = df["rating_idx"].to_numpy(dtype=np.int64)
        self.sector_idx = np.array([SECTOR_TO_INT.get(str(s), -1) for s in df["sector"]], dtype=np.int64)
        self.tenor_years = df["tenor_years"].to_numpy(dtype=np.float64)
        self.spreads = df["observed_spread_bps"].to_numpy(dtype=np.float64)

        self.by_bond = {}
        for bid, dt, sp in zip(self.bond_ids, self.dates, self.spreads):
            b_dates, b_spreads = self.by_bond.setdefault(str(bid), ([], []))
            b_dates.append(dt)
            b_spreads.append(float(sp))

    def cutoff_index(self, as_of_date: date) -> int:
        """Return index end such that all trades [:end] have trade_date < as_of_date."""
        return bisect_left(self.dates, as_of_date)

    def own_last_trade(self, bond_id: str, as_of_date: date) -> tuple[float | None, float]:
        """Return (last_spread_bps, days_since_trade) using only trades strictly before as_of_date."""
        entry = self.by_bond.get(bond_id)
        if entry is None:
            return None, MAX_MISSING_DAYS_SINCE_TRADE
        b_dates, b_spreads = entry
        idx = bisect_left(b_dates, as_of_date)
        if idx == 0:
            return None, MAX_MISSING_DAYS_SINCE_TRADE
        days = float((as_of_date - b_dates[idx - 1]).days)
        return float(b_spreads[idx - 1]), min(days, MAX_MISSING_DAYS_SINCE_TRADE)

    def recent_market_median_spread(
        self,
        as_of_date: date,
        lookback_days: int = 20,
        fallback_median: float = 150.0,
    ) -> float:
        """Rolling median of all observed spreads in [as_of_date - lookback_days, as_of_date)."""
        end = self.cutoff_index(as_of_date)
        if end == 0:
            return fallback_median
        start_ordinal = as_of_date.toordinal() - lookback_days
        start = int(np.searchsorted(self.trade_day_ordinals[:end], start_ordinal, side="left"))
        if start >= end:
            # Fall back to last 50 prior trades if window is empty
            start = max(0, end - 50)
        return float(np.median(self.spreads[start:end]))


FEATURE_COLUMNS: tuple[str, ...] = (
    "rating_idx",
    "tenor_years",
    "sqrt_tenor",
    "log_tenor",
    "coupon_rate",
    "bond_type_idx",
    "day_count_idx",
    "sector_idx",
    "baseline_spread_bps",
    "effective_comp_count",
    "comp_spread_iqr",
    "has_own_history",
    "own_last_spread_bps",
    "own_spread_diff_bps",
    "days_since_last_bond_trade",
    "market_recent_median_spread",
)
