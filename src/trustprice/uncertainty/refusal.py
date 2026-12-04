"""Three-way refusal decision policy (QUOTE / QUOTE_WITH_CAUTION / MANUAL_REVIEW)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from enum import Enum

import numpy as np
import pandas as pd

from trustprice.data.splits import START_DATE, STRESS_END_DAY_IDX, STRESS_START_DAY_IDX
from trustprice.models.features import FEATURE_COLUMNS

OOD_FEATURE_COLS: tuple[str, ...] = (
    "rating_idx",
    "tenor_years",
    "coupon_rate",
    "baseline_spread_bps",
    "market_recent_median_spread",
)
OOD_FEATURE_INDICES: tuple[int, ...] = tuple(FEATURE_COLUMNS.index(c) for c in OOD_FEATURE_COLS)
EFF_COMP_IDX: int = FEATURE_COLUMNS.index("effective_comp_count")
DAYS_STALE_IDX: int = FEATURE_COLUMNS.index("days_since_last_bond_trade")


class Decision(str, Enum):
    """Valuation quoting decision."""

    QUOTE = "QUOTE"
    QUOTE_WITH_CAUTION = "QUOTE_WITH_CAUTION"
    MANUAL_REVIEW = "MANUAL_REVIEW"


@dataclass(frozen=True)
class RefusalThresholds:
    """Thresholds learned strictly from train and calibration data (never test)."""

    train_ood_mean: np.ndarray
    train_ood_std: np.ndarray
    seen_sectors: frozenset[str]
    seen_issuers: frozenset[str]
    caution_min_eff_comp: float
    review_min_eff_comp: float
    caution_max_ood: float
    review_max_ood: float
    caution_max_days_stale: float
    review_max_days_stale: float
    caution_max_width_bps: float
    review_max_width_bps: float
    limited_training_data: bool


@dataclass(frozen=True)
class DecisionResult:
    """Output of the refusal policy."""

    decision: Decision
    price_status: str  # "QUOTABLE", "CAUTION", or "INDICATIVE_ONLY"
    reason_codes: tuple[str, ...]
    plain_reason: str
    ood_distance: float
    effective_comp_count: float
    days_since_last_trade: float
    width_drivers: dict[str, float]


def fit_refusal_thresholds(
    X_train: np.ndarray,
    train_sectors: set[str],
    train_issuers: set[str],
    X_cal: np.ndarray,
    cal_widths_90_bps: np.ndarray,
    limited_training_data: bool = False,
) -> RefusalThresholds:
    """Fit OOD statistics on train and refusal thresholds on calibration percentiles only."""
    ood_train = X_train[:, OOD_FEATURE_INDICES]
    mean = np.mean(ood_train, axis=0)
    std = np.maximum(1e-6, np.std(ood_train, axis=0))

    ood_cal = X_cal[:, OOD_FEATURE_INDICES]
    cal_dists = np.sqrt(np.mean(((ood_cal - mean) / std) ** 2, axis=1))
    cal_eff = X_cal[:, EFF_COMP_IDX]
    cal_days = X_cal[:, DAYS_STALE_IDX]
    bounded_widths = cal_widths_90_bps[np.isfinite(cal_widths_90_bps)]
    if len(bounded_widths) == 0:
        bounded_widths = np.array([150.0])

    caution_min_eff = max(2.0, float(np.percentile(cal_eff, 10)))
    review_min_eff = max(1.0, min(caution_min_eff, float(np.percentile(cal_eff, 5))))

    caution_max_ood = float(np.percentile(cal_dists, 90))
    review_max_ood = max(caution_max_ood, float(np.percentile(cal_dists, 95)))

    caution_max_days = float(np.percentile(cal_days, 85))
    review_max_days = max(caution_max_days, float(np.percentile(cal_days, 95)))

    caution_max_width = float(np.percentile(bounded_widths, 85))
    review_max_width = max(caution_max_width, float(np.percentile(bounded_widths, 95)))

    return RefusalThresholds(
        train_ood_mean=mean,
        train_ood_std=std,
        seen_sectors=frozenset(train_sectors),
        seen_issuers=frozenset(train_issuers),
        caution_min_eff_comp=caution_min_eff,
        review_min_eff_comp=review_min_eff,
        caution_max_ood=caution_max_ood,
        review_max_ood=review_max_ood,
        caution_max_days_stale=caution_max_days,
        review_max_days_stale=review_max_days,
        caution_max_width_bps=caution_max_width,
        review_max_width_bps=review_max_width,
        limited_training_data=limited_training_data,
    )


def compute_ood_distance(x_row: np.ndarray, thresholds: RefusalThresholds) -> float:
    """Standardized RMS distance from training feature distribution."""
    vals = x_row[list(OOD_FEATURE_INDICES)]
    return float(np.sqrt(np.mean(((vals - thresholds.train_ood_mean) / thresholds.train_ood_std) ** 2)))


def evaluate_decision(
    x_row: np.ndarray,
    sector: str,
    issuer_id: str,
    interval_width_bps: float | None,
    sigma_bps: float,
    staleness_factor: float,
    thresholds: RefusalThresholds,
    curve_gap_days: int = 0,
    max_curve_gap_days: int = 7,
) -> DecisionResult:
    """Apply explicit three-way decision rules and collect all matching reason codes."""
    eff_comp = float(x_row[EFF_COMP_IDX])
    days_stale = float(x_row[DAYS_STALE_IDX])
    ood_dist = compute_ood_distance(x_row, thresholds)

    review_reasons: list[str] = []
    caution_reasons: list[str] = []

    if thresholds.limited_training_data:
        review_reasons.append("LIMITED_TRAINING_DATA")

    if interval_width_bps is None or not math.isfinite(interval_width_bps):
        review_reasons.append("UNBOUNDED_INTERVAL")
    elif interval_width_bps >= thresholds.review_max_width_bps:
        review_reasons.append("WIDE_INTERVAL")
    elif interval_width_bps >= thresholds.caution_max_width_bps:
        caution_reasons.append("WIDE_INTERVAL")

    if eff_comp <= 0.0:
        review_reasons.append("NO_COMPARABLES")
    elif eff_comp < thresholds.review_min_eff_comp:
        review_reasons.append("LOW_COMPARABLE_SUPPORT")
    elif eff_comp < thresholds.caution_min_eff_comp:
        caution_reasons.append("LOW_COMPARABLE_SUPPORT")

    if sector not in thresholds.seen_sectors:
        review_reasons.append("UNSEEN_CATEGORY")
    elif issuer_id not in thresholds.seen_issuers:
        caution_reasons.append("UNSEEN_CATEGORY")

    if ood_dist >= thresholds.review_max_ood:
        review_reasons.append("HIGH_FEATURE_DISTANCE")
    elif ood_dist >= thresholds.caution_max_ood:
        caution_reasons.append("HIGH_FEATURE_DISTANCE")

    if days_stale >= thresholds.review_max_days_stale:
        review_reasons.append("STALE_TRADE_HISTORY")
    elif days_stale >= thresholds.caution_max_days_stale:
        caution_reasons.append("STALE_TRADE_HISTORY")

    if curve_gap_days > max_curve_gap_days:
        caution_reasons.append("STALE_CURVE")

    all_reasons = review_reasons + [r for r in caution_reasons if r not in review_reasons]

    if review_reasons:
        decision = Decision.MANUAL_REVIEW
        price_status = "INDICATIVE_ONLY"
        plain = f"Manual review required ({', '.join(all_reasons)}). Price is indicative only."
    elif caution_reasons:
        decision = Decision.QUOTE_WITH_CAUTION
        price_status = "CAUTION"
        plain = f"Quote with caution ({', '.join(all_reasons)})."
    else:
        decision = Decision.QUOTE
        price_status = "QUOTABLE"
        all_reasons = ["OK_WITHIN_CALIBRATED_BOUNDS"]
        plain = "Quotable within calibrated bounds and comparable support."

    drivers = {
        "sigma_bps": round(float(sigma_bps), 3),
        "staleness_factor": round(float(staleness_factor), 3),
        "effective_comp_count": round(eff_comp, 3),
        "ood_distance": round(ood_dist, 3),
        "days_since_last_trade": round(days_stale, 1),
    }

    return DecisionResult(
        decision=decision,
        price_status=price_status,
        reason_codes=tuple(all_reasons),
        plain_reason=plain,
        ood_distance=ood_dist,
        effective_comp_count=eff_comp,
        days_since_last_trade=days_stale,
        width_drivers=drivers,
    )


def summarize_refusal_performance(
    actual: np.ndarray,
    pred: np.ndarray,
    lo_90: np.ndarray,
    hi_90: np.ndarray,
    decisions: list[Decision],
    dates: list[date],
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare accepted vs refused cases across periods and vs random refusal baseline."""
    rng = np.random.default_rng(seed)
    dec_arr = np.array([d.value for d in decisions], dtype=object)
    refused_mask = dec_arr == Decision.MANUAL_REVIEW.value
    abs_err = np.abs(pred - actual)
    covered = (actual >= lo_90) & (actual <= hi_90)
    widths = np.where(np.isfinite(lo_90) & np.isfinite(hi_90), hi_90 - lo_90, np.nan)

    periods = np.array(
        [
            "before_stress"
            if (d - START_DATE).days < STRESS_START_DAY_IDX
            else ("during_stress" if (d - START_DATE).days <= STRESS_END_DAY_IDX else "after_stress")
            for d in dates
        ],
        dtype=object,
    )

    period_rows: list[dict[str, object]] = []
    for p_name in ("overall", "before_stress", "during_stress", "after_stress"):
        pm = np.ones(len(actual), dtype=bool) if p_name == "overall" else (periods == p_name)
        n_total = int(np.sum(pm))
        if n_total == 0:
            continue
        ref_m = pm & refused_mask
        acc_m = pm & (~refused_mask)
        n_ref = int(np.sum(ref_m))
        ref_rate = n_ref / n_total

        acc_mae = float(np.mean(abs_err[acc_m])) if np.any(acc_m) else float("nan")
        ref_mae = float(np.mean(abs_err[ref_m])) if np.any(ref_m) else float("nan")
        all_mae = float(np.mean(abs_err[pm]))
        acc_cov = float(np.mean(covered[acc_m])) if np.any(acc_m) else float("nan")
        ref_cov = float(np.mean(covered[ref_m])) if np.any(ref_m) else float("nan")

        # Random refusal of the same count n_ref inside this period
        if 0 < n_ref < n_total:
            idx_pool = np.where(pm)[0]
            rand_acc_maes = []
            for _ in range(20):
                rand_ref = set(rng.choice(idx_pool, size=n_ref, replace=False).tolist())
                rand_acc = [i for i in idx_pool if i not in rand_ref]
                rand_acc_maes.append(float(np.mean(abs_err[rand_acc])))
            rand_acc_mae = float(np.mean(rand_acc_maes))
        else:
            rand_acc_mae = all_mae

        period_rows.append(
            {
                "period": p_name,
                "n": n_total,
                "refused_n": n_ref,
                "refusal_rate": round(ref_rate, 4),
                "all_mae": round(all_mae, 2),
                "accepted_mae": round(acc_mae, 2) if not math.isnan(acc_mae) else None,
                "refused_mae": round(ref_mae, 2) if not math.isnan(ref_mae) else None,
                "random_accepted_mae": round(rand_acc_mae, 2),
                "error_reduction_vs_random": round(rand_acc_mae - acc_mae, 2)
                if not math.isnan(acc_mae)
                else None,
                "accepted_cov90": round(acc_cov, 4) if not math.isnan(acc_cov) else None,
                "refused_cov90": round(ref_cov, 4) if not math.isnan(ref_cov) else None,
                "accepted_width90": round(float(np.nanmean(widths[acc_m])), 2) if np.any(acc_m) else None,
            }
        )

    # Sweep width-based refusal curve (0% to 50% refusal rate)
    curve_rows: list[dict[str, object]] = []
    valid_w = np.where(np.isfinite(widths), widths, np.inf)
    for target_rate in (0.0, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50):
        k_keep = max(1, int(round((1.0 - target_rate) * len(actual))))
        order = np.argsort(valid_w)[:k_keep]
        curve_rows.append(
            {
                "refusal_rate": round(1.0 - len(order) / len(actual), 4),
                "accepted_n": len(order),
                "accepted_mae": round(float(np.mean(abs_err[order])), 2),
                "accepted_cov90": round(float(np.mean(covered[order])), 4),
                "accepted_width90": round(float(np.nanmean(widths[order])), 2),
            }
        )

    return pd.DataFrame(period_rows), pd.DataFrame(curve_rows)
