"""Time-ordered dataset splits and point-in-time lookup utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from trustprice.data.schema import MarketDataset

START_DATE = date(2024, 1, 1)
TRAIN_END_DAY_IDX = 420
CAL_END_DAY_IDX = 560
TOTAL_DAYS = 730
STRESS_START_DAY_IDX = 600
STRESS_END_DAY_IDX = 660

DEFAULT_TRAIN_END_DATE = START_DATE + timedelta(days=TRAIN_END_DAY_IDX)  # exclusive: < train_end
DEFAULT_CAL_END_DATE = START_DATE + timedelta(days=CAL_END_DAY_IDX)      # exclusive: < cal_end
MIN_CALIBRATION_BUCKET_SIZE = 30


@dataclass(frozen=True)
class TimeSplits:
    """Strictly time-ordered train, calibration, and test MarketDatasets."""

    train: MarketDataset
    calibration: MarketDataset
    test: MarketDataset
    train_end: date
    cal_end: date


def _filter_dataset_by_date(
    dataset: MarketDataset,
    start_inclusive: date | None,
    end_exclusive: date | None,
) -> MarketDataset:
    """Slice trades, curves, and rating_events strictly by date."""
    trades = dataset.trades
    curves = dataset.curves
    events = dataset.rating_events

    if start_inclusive is not None:
        if not trades.empty:
            trades = trades[trades["trade_date"] >= start_inclusive]
        if not curves.empty:
            curves = curves[curves["curve_date"] >= start_inclusive]
    if end_exclusive is not None:
        if not trades.empty:
            trades = trades[trades["trade_date"] < end_exclusive]
        if not curves.empty:
            curves = curves[curves["curve_date"] < end_exclusive]
        if not events.empty:
            events = events[events["announced_date"] < end_exclusive]

    return MarketDataset(
        bonds=dataset.bonds.copy(),
        trades=trades.reset_index(drop=True),
        curves=curves.reset_index(drop=True),
        rating_events=events.reset_index(drop=True),
        is_synthetic=dataset.is_synthetic,
    )


def split_by_time(
    dataset: MarketDataset,
    train_end: date = DEFAULT_TRAIN_END_DATE,
    cal_end: date = DEFAULT_CAL_END_DATE,
) -> TimeSplits:
    """Split a MarketDataset strictly by time into train, calibration, and test."""
    if cal_end <= train_end:
        raise ValueError(f"cal_end ({cal_end}) must be after train_end ({train_end})")

    train_ds = _filter_dataset_by_date(dataset, None, train_end)
    cal_ds = _filter_dataset_by_date(dataset, train_end, cal_end)
    test_ds = _filter_dataset_by_date(dataset, cal_end, None)

    return TimeSplits(
        train=train_ds,
        calibration=cal_ds,
        test=test_ds,
        train_end=train_end,
        cal_end=cal_end,
    )


def get_point_in_time_rating(
    bond_id: str,
    as_of_date: date,
    rating_events: pd.DataFrame,
    initial_rating: str,
) -> str:
    """Return the bond's rating using only events announced on or before as_of_date."""
    if rating_events.empty:
        return initial_rating

    mask = (rating_events["bond_id"] == bond_id) & (rating_events["announced_date"] <= as_of_date)
    relevant = rating_events.loc[mask]
    if relevant.empty:
        return initial_rating

    latest = relevant.sort_values("announced_date").iloc[-1]
    return str(latest["new_rating"])


def summarize_trade_counts(
    splits: TimeSplits,
    bond_liquidity: dict[str, str],
) -> tuple[pd.DataFrame, list[str]]:
    """Count trades by (split, liquidity_tier) and flag small calibration buckets (< 30)."""
    rows: list[dict[str, object]] = []
    warnings: list[str] = []

    for split_name, ds in (
        ("train", splits.train),
        ("calibration", splits.calibration),
        ("test", splits.test),
    ):
        counts: dict[str, int] = {"liquid": 0, "semi_liquid": 0, "illiquid": 0}
        if not ds.trades.empty:
            for bid in ds.trades["bond_id"]:
                tier = bond_liquidity.get(str(bid), "illiquid")
                counts[tier] = counts.get(tier, 0) + 1
        for tier, cnt in counts.items():
            rows.append({"split": split_name, "liquidity_tier": tier, "trade_count": cnt})
            if split_name == "calibration" and cnt < MIN_CALIBRATION_BUCKET_SIZE:
                warnings.append(
                    f"Calibration bucket '{tier}' has {cnt} trades (< {MIN_CALIBRATION_BUCKET_SIZE}); "
                    "use pooled calibration fallback."
                )

    return pd.DataFrame(rows), warnings
