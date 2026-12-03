"""Data contracts and validated CSV schema loaders for TrustPrice."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable

import pandas as pd

from trustprice.bonds.daycount import DayCountConvention
from trustprice.bonds.schedule import BondType

VALID_RATINGS: tuple[str, ...] = ("AAA", "AA", "A", "BBB", "BB", "B")
RATING_TO_INT: dict[str, int] = {r: idx for idx, r in enumerate(VALID_RATINGS)}
VALID_SECTORS: tuple[str, ...] = ("Financials", "Utilities", "Industrials", "Energy", "Tech")
VALID_LIQUIDITY_TIERS: tuple[str, ...] = ("liquid", "semi_liquid", "illiquid")

BONDS_REQUIRED_COLUMNS: tuple[str, ...] = (
    "bond_id",
    "bond_type",
    "issue_date",
    "maturity_date",
    "coupon_rate",
    "frequency",
    "day_count",
    "face_value",
    "sector",
    "issuer_id",
    "rating",
)

TRADES_REQUIRED_COLUMNS: tuple[str, ...] = (
    "trade_id",
    "bond_id",
    "trade_date",
    "clean_price",
    "volume",
)

CURVES_REQUIRED_COLUMNS: tuple[str, ...] = (
    "curve_date",
    "tenor_years",
    "zero_rate",
)

RATING_EVENTS_REQUIRED_COLUMNS: tuple[str, ...] = (
    "bond_id",
    "announced_date",
    "new_rating",
)


@dataclass(frozen=True)
class RowError:
    """Structured row-level validation error."""

    table: str
    row_number: int
    field: str
    reason: str


class DataValidationError(ValueError):
    """Raised when strict CSV validation fails."""

    def __init__(self, errors: list[RowError]) -> None:
        self.errors = errors
        preview = "; ".join(
            f"{e.table} row {e.row_number} ({e.field}): {e.reason}" for e in errors[:5]
        )
        suffix = f" ... (+{len(errors) - 5} more)" if len(errors) > 5 else ""
        super().__init__(f"Data validation failed with {len(errors)} error(s): {preview}{suffix}")


@dataclass(frozen=True)
class MarketDataset:
    """Observable market data only. Never contains hidden true spreads or simulator internals."""

    bonds: pd.DataFrame
    trades: pd.DataFrame
    curves: pd.DataFrame
    rating_events: pd.DataFrame
    is_synthetic: bool = True


def _parse_iso_date(raw: str) -> date:
    return date.fromisoformat(raw.strip())


def _parse_finite_float(raw: str) -> float:
    val = float(raw.strip())
    if not math.isfinite(val):
        raise ValueError("must be finite")
    return val


def _read_csv_rows(source: str | Path | io.StringIO) -> tuple[list[str], list[dict[str, str]]]:
    if isinstance(source, Path):
        text = source.read_text(encoding="utf-8")
    elif isinstance(source, io.StringIO):
        text = source.getvalue()
    else:
        path = Path(source)
        text = path.read_text(encoding="utf-8") if path.exists() else source

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return [], []
    return list(reader.fieldnames), list(reader)


def _check_required_columns(
    table: str,
    fieldnames: list[str],
    required: Iterable[str],
) -> list[RowError]:
    present = set(fieldnames)
    missing = [col for col in required if col not in present]
    if missing:
        return [RowError(table=table, row_number=0, field=",".join(missing), reason="Missing required column(s)")]
    return []


def validate_and_load_csv(
    bonds_csv: str | Path | io.StringIO,
    trades_csv: str | Path | io.StringIO,
    curves_csv: str | Path | io.StringIO,
    rating_events_csv: str | Path | io.StringIO | None = None,
    *,
    strict: bool = True,
    is_synthetic: bool = False,
) -> tuple[MarketDataset, list[RowError]]:
    """Load and validate evaluator CSV inputs, rejecting bad rows with reasons."""
    errors: list[RowError] = []

    b_cols, b_rows = _read_csv_rows(bonds_csv)
    t_cols, t_rows = _read_csv_rows(trades_csv)
    c_cols, c_rows = _read_csv_rows(curves_csv)

    errors.extend(_check_required_columns("bonds", b_cols, BONDS_REQUIRED_COLUMNS))
    errors.extend(_check_required_columns("trades", t_cols, TRADES_REQUIRED_COLUMNS))
    errors.extend(_check_required_columns("curves", c_cols, CURVES_REQUIRED_COLUMNS))

    valid_bonds: list[dict[str, object]] = []
    bond_dates: dict[str, tuple[date, date]] = {}

    if not any(e.table == "bonds" and e.row_number == 0 for e in errors):
        for idx, row in enumerate(b_rows, start=1):
            try:
                bond_id = (row.get("bond_id") or "").strip()
                if not bond_id:
                    raise ValueError("bond_id cannot be empty")
                if bond_id in bond_dates:
                    raise ValueError(f"duplicate bond_id '{bond_id}'")

                btype = BondType((row.get("bond_type") or "").strip())
                issue_dt = _parse_iso_date(row.get("issue_date") or "")
                mat_dt = _parse_iso_date(row.get("maturity_date") or "")
                if mat_dt <= issue_dt:
                    raise ValueError("maturity_date must be after issue_date")

                coupon = _parse_finite_float(row.get("coupon_rate") or "")
                if coupon < 0.0:
                    raise ValueError("coupon_rate must be non-negative")

                freq = int((row.get("frequency") or "").strip())
                if btype == BondType.ZERO and freq != 0:
                    raise ValueError("zero-coupon bond must have frequency=0")
                if btype != BondType.ZERO and freq not in (1, 2, 4, 12):
                    raise ValueError("coupon bond frequency must be 1, 2, 4, or 12")

                dc = DayCountConvention((row.get("day_count") or "").strip())
                face = _parse_finite_float(row.get("face_value") or "")
                if face <= 0.0:
                    raise ValueError("face_value must be positive")

                sector = (row.get("sector") or "").strip()
                if not sector:
                    raise ValueError("sector cannot be empty")

                issuer_id = (row.get("issuer_id") or "").strip()
                if not issuer_id:
                    raise ValueError("issuer_id cannot be empty")

                rating = (row.get("rating") or "").strip()
                if rating not in RATING_TO_INT:
                    raise ValueError(f"invalid rating '{rating}'")

                bond_dates[bond_id] = (issue_dt, mat_dt)
                valid_bonds.append(
                    {
                        "bond_id": bond_id,
                        "bond_type": btype.value,
                        "issue_date": issue_dt,
                        "maturity_date": mat_dt,
                        "coupon_rate": coupon,
                        "frequency": freq,
                        "day_count": dc.value,
                        "face_value": face,
                        "sector": sector,
                        "issuer_id": issuer_id,
                        "rating": rating,
                    }
                )
            except Exception as exc:
                errors.append(RowError(table="bonds", row_number=idx, field="row", reason=str(exc)))

    valid_trades: list[dict[str, object]] = []
    if not any(e.table == "trades" and e.row_number == 0 for e in errors):
        for idx, row in enumerate(t_rows, start=1):
            try:
                trade_id = (row.get("trade_id") or "").strip()
                if not trade_id:
                    raise ValueError("trade_id cannot be empty")
                bond_id = (row.get("bond_id") or "").strip()
                if bond_id not in bond_dates:
                    raise ValueError(f"unknown bond_id '{bond_id}'")
                trade_dt = _parse_iso_date(row.get("trade_date") or "")
                issue_dt, mat_dt = bond_dates[bond_id]
                if trade_dt < issue_dt or trade_dt >= mat_dt:
                    raise ValueError("trade_date must be in [issue_date, maturity_date)")
                clean_price = _parse_finite_float(row.get("clean_price") or "")
                if clean_price <= 0.0:
                    raise ValueError("clean_price must be positive")
                volume = _parse_finite_float(row.get("volume") or "")
                if volume <= 0.0:
                    raise ValueError("volume must be positive")
                valid_trades.append(
                    {
                        "trade_id": trade_id,
                        "bond_id": bond_id,
                        "trade_date": trade_dt,
                        "clean_price": clean_price,
                        "volume": volume,
                    }
                )
            except Exception as exc:
                errors.append(RowError(table="trades", row_number=idx, field="row", reason=str(exc)))

    valid_curves: list[dict[str, object]] = []
    if not any(e.table == "curves" and e.row_number == 0 for e in errors):
        for idx, row in enumerate(c_rows, start=1):
            try:
                curve_dt = _parse_iso_date(row.get("curve_date") or "")
                tenor = _parse_finite_float(row.get("tenor_years") or "")
                if tenor <= 0.0:
                    raise ValueError("tenor_years must be positive")
                rate = _parse_finite_float(row.get("zero_rate") or "")
                valid_curves.append(
                    {
                        "curve_date": curve_dt,
                        "tenor_years": tenor,
                        "zero_rate": rate,
                    }
                )
            except Exception as exc:
                errors.append(RowError(table="curves", row_number=idx, field="row", reason=str(exc)))

    valid_events: list[dict[str, object]] = []
    if rating_events_csv is not None:
        r_cols, r_rows = _read_csv_rows(rating_events_csv)
        r_col_errs = _check_required_columns("rating_events", r_cols, RATING_EVENTS_REQUIRED_COLUMNS)
        errors.extend(r_col_errs)
        if not r_col_errs:
            for idx, row in enumerate(r_rows, start=1):
                try:
                    bond_id = (row.get("bond_id") or "").strip()
                    if bond_id not in bond_dates:
                        raise ValueError(f"unknown bond_id '{bond_id}'")
                    ann_dt = _parse_iso_date(row.get("announced_date") or "")
                    new_rating = (row.get("new_rating") or "").strip()
                    if new_rating not in RATING_TO_INT:
                        raise ValueError(f"invalid rating '{new_rating}'")
                    valid_events.append(
                        {
                            "bond_id": bond_id,
                            "announced_date": ann_dt,
                            "new_rating": new_rating,
                        }
                    )
                except Exception as exc:
                    errors.append(
                        RowError(table="rating_events", row_number=idx, field="row", reason=str(exc))
                    )

    if strict and errors:
        raise DataValidationError(errors)

    bonds_df = pd.DataFrame(valid_bonds, columns=list(BONDS_REQUIRED_COLUMNS))
    trades_df = pd.DataFrame(valid_trades, columns=list(TRADES_REQUIRED_COLUMNS))
    curves_df = pd.DataFrame(valid_curves, columns=list(CURVES_REQUIRED_COLUMNS))
    events_df = pd.DataFrame(valid_events, columns=list(RATING_EVENTS_REQUIRED_COLUMNS))

    dataset = MarketDataset(
        bonds=bonds_df,
        trades=trades_df,
        curves=curves_df,
        rating_events=events_df,
        is_synthetic=is_synthetic,
    )
    return dataset, errors
