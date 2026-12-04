"""Valuation passport schema, deterministic hashes, and CSV/JSON safety helpers."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field


def compute_code_version_hash() -> str:
    """Compute SHA-256 over all source Python files under src/trustprice (works without .git)."""
    src_root = Path(__file__).resolve().parents[1]
    hasher = hashlib.sha256()
    for py_file in sorted(src_root.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(src_root).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(py_file.read_bytes())
    return hasher.hexdigest()[:16]


def compute_dataframe_hash(df: pd.DataFrame) -> str:
    """Compute a deterministic SHA-256 hash of a DataFrame's columns and values."""
    hasher = hashlib.sha256()
    hasher.update(",".join(str(c) for c in df.columns).encode("utf-8"))
    if not df.empty:
        row_hashes = pd.util.hash_pandas_object(df, index=False).to_numpy()
        hasher.update(row_hashes.tobytes())
    return hasher.hexdigest()[:16]


def compute_model_hash(model_params: dict[str, Any], staleness_coef: float, cal_sources: dict[str, Any]) -> str:
    """Compute deterministic hash of fitted model parameters and calibration metadata."""
    payload = json.dumps(
        {
            "model_params": model_params,
            "staleness_coef": round(float(staleness_coef), 8),
            "cal_sources": cal_sources,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def sanitize_csv_cell(value: Any) -> str:
    """Protect CSV output against spreadsheet formula injection (=, +, -, @, tab, CR)."""
    text = str(value)
    if not text:
        return ""
    if text[0] in ("=", "+", "-", "@", "\t", "\r"):
        # Allow valid negative numbers like -12.34
        if text[0] == "-":
            try:
                float(text)
                return text
            except ValueError:
                pass
        return "'" + text
    return text


def ensure_finite_json(obj: Any) -> Any:
    """Recursively validate that no NaN or infinite floats appear in JSON payloads."""
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float encountered in JSON output: {obj}")
        return obj
    if isinstance(obj, dict):
        return {k: ensure_finite_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [ensure_finite_json(v) for v in obj]
    return obj


class ComparableInfo(BaseModel):
    """Comparable trade returned in a valuation passport."""

    bond_id: str
    trade_date: date
    observed_spread_bps: float
    adjusted_spread_bps: float
    weight: float


class IntervalSummary(BaseModel):
    """Spread and price interval at a single coverage level."""

    level: float
    spread_lower_bps: float | None
    spread_upper_bps: float | None
    price_lower: float | None
    price_upper: float | None
    status: str
    calibration_source: str


class ValuationPassport(BaseModel):
    """Auditable valuation record for a single bond valuation."""

    bond_id: str
    as_of_date: date
    aci_state_as_of_date: date
    train_end_date: date | None = None
    cal_end_date: date | None = None
    method: str
    interval_level: float
    is_synthetic_data: bool = True
    inputs: dict[str, Any]
    point_spread_bps: float
    baseline_spread_bps: float
    point_clean_price: float
    point_dirty_price: float
    accrued_interest: float
    modified_duration: float
    dv01: float
    price_status: str  # QUOTABLE | CAUTION | INDICATIVE_ONLY
    decision: str      # QUOTE | QUOTE_WITH_CAUTION | MANUAL_REVIEW
    reason_codes: list[str]
    plain_reason: str
    intervals: list[IntervalSummary]
    comparables: list[ComparableInfo]
    width_drivers: dict[str, float]
    data_hash: str
    model_hash: str
    code_version_hash: str
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
