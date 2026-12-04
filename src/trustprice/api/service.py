"""Singleton valuation engine, artifact persistence, batch CSV, and stress scenarios."""

from __future__ import annotations

import csv
import io
import logging
import math
import os
import pickle
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from trustprice.bonds import (
    BondSpec,
    BondType,
    DayCountConvention,
    ZeroCurve,
    dv01,
    modified_duration,
    price_from_spread,
)
from trustprice.data import (
    DEFAULT_CAL_END_DATE,
    DEFAULT_TRAIN_END_DATE,
    RATING_TO_INT,
    VALID_LIQUIDITY_TIERS,
    VALID_RATINGS,
    MarketDataset,
    RowError,
    SyntheticMarketResult,
    generate_synthetic_market,
)
from trustprice.models import (
    FEATURE_COLUMNS,
    BondQuery,
    MonotonicSpreadModel,
    TradeHistoryIndex,
    build_bond_specs,
    build_daily_curves,
    build_rating_timeline,
    point_in_time_rating,
    solve_observed_trade_spreads,
)
from trustprice.models.ml_model import _build_ladder_features_for_query
from trustprice.uncertainty import (
    COVERAGE_LEVELS,
    AdaptiveConformalUpdater,
    SigmaEstimator,
    SplitConformalCalibrator,
    UncertaintyReport,
    evaluate_uncertainty,
    spread_bounds_to_price_bounds,
)
from trustprice.uncertainty.refusal import (
    RefusalThresholds,
    evaluate_decision,
    fit_refusal_thresholds,
    summarize_refusal_performance,
)
from trustprice.api.passport import (
    ComparableInfo,
    IntervalSummary,
    ValuationPassport,
    compute_code_version_hash,
    compute_dataframe_hash,
    compute_model_hash,
)

LOGGER = logging.getLogger(__name__)
DEFAULT_ARTIFACT_PATH = Path(tempfile.gettempdir()) / "trustprice_engine_seed42.pkl"
ARTIFACT_SCHEMA_VERSION = 2
MAX_BATCH_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_BATCH_ROWS = 5000
MAX_CURVE_GAP_DAYS = 7


def _infer_liquidity_from_train(bonds_df: pd.DataFrame, train_df: pd.DataFrame) -> dict[str, str]:
    """Infer observable liquidity tier strictly from train trade counts (zero leakage)."""
    counts = train_df["bond_id"].astype(str).value_counts().to_dict() if not train_df.empty else {}
    tiers: dict[str, str] = {}
    for bid in bonds_df["bond_id"].astype(str):
        c = int(counts.get(bid, 0))
        if c >= 15:
            tiers[bid] = "liquid"
        elif c >= 4:
            tiers[bid] = "semi_liquid"
        else:
            tiers[bid] = "illiquid"
    return tiers


@dataclass
class TrustPriceEngine:
    """In-memory trained valuation engine (never retrains on requests)."""

    seed: int
    n_bonds: int
    is_synthetic: bool
    train_end_date: date
    cal_end_date: date
    dataset: MarketDataset
    bond_liquidity: dict[str, str]
    bond_specs: dict[str, BondSpec]
    daily_curves: dict[date, ZeroCurve]
    rating_timeline: dict[str, list[tuple[date, str]]]
    history: TradeHistoryIndex
    spread_model: MonotonicSpreadModel
    sigma_estimator: SigmaEstimator
    calibrator: SplitConformalCalibrator
    aci_updater: AdaptiveConformalUpdater
    aci_state_as_of_date: date
    refusal_thresholds: RefusalThresholds
    uncertainty_report: UncertaintyReport | None
    refusal_period_summary: list[dict[str, Any]]
    refusal_curve: list[dict[str, Any]]
    data_hash: str
    model_hash: str
    code_version_hash: str
    artifact_version: int = ARTIFACT_SCHEMA_VERSION
    ready: bool = True

    @classmethod
    def build_from_dataset(
        cls,
        dataset: MarketDataset,
        *,
        train_end: date | None = None,
        cal_end: date | None = None,
        seed: int = 42,
        bond_liquidity: dict[str, str] | None = None,
        market_result: SyntheticMarketResult | None = None,
        verbose: bool = True,
    ) -> TrustPriceEngine:
        """Train, calibrate, and build an engine strictly from the supplied MarketDataset."""
        if dataset.bonds.empty:
            raise ValueError("Cannot build engine: bonds table is empty")
        if dataset.curves.empty:
            raise ValueError("Cannot build engine: curves table is empty")
        if dataset.trades.empty:
            raise ValueError("Cannot build engine: trades table is empty")

        bond_specs = build_bond_specs(dataset.bonds)
        daily_curves = build_daily_curves(dataset.curves)
        rating_timeline = build_rating_timeline(dataset.rating_events)
        solved = solve_observed_trade_spreads(
            dataset, bond_specs=bond_specs, daily_curves=daily_curves, rating_timeline=rating_timeline
        )
        all_solved = solved.trades
        if all_solved.empty or len(all_solved) < 12:
            raise ValueError(
                f"Insufficient solvable trades ({len(all_solved)}); require at least 12 solved trades."
            )

        unique_dates = sorted(all_solved["trade_date"].unique())
        if len(unique_dates) < 6:
            raise ValueError(
                f"Insufficient unique trade dates ({len(unique_dates)}); require at least 6 dates for train/cal/test."
            )

        if train_end is None or cal_end is None:
            t_idx = max(3, min(len(unique_dates) - 3, int(round(0.55 * len(unique_dates)))))
            c_idx = max(t_idx + 1, min(len(unique_dates) - 1, int(round(0.75 * len(unique_dates)))))
            chosen_train_end = train_end or unique_dates[t_idx]
            chosen_cal_end = cal_end or unique_dates[c_idx]
        else:
            chosen_train_end = train_end
            chosen_cal_end = cal_end

        if chosen_cal_end <= chosen_train_end:
            raise ValueError(
                f"cal_end ({chosen_cal_end}) must be strictly after train_end ({chosen_train_end})"
            )

        train_df = all_solved[all_solved["trade_date"] < chosen_train_end].reset_index(drop=True)
        cal_df = all_solved[
            (all_solved["trade_date"] >= chosen_train_end)
            & (all_solved["trade_date"] < chosen_cal_end)
        ].reset_index(drop=True)
        test_df = all_solved[all_solved["trade_date"] >= chosen_cal_end].reset_index(drop=True)

        if len(train_df) < 10:
            raise ValueError(
                f"Insufficient training trades before {chosen_train_end} ({len(train_df)} < 10)."
            )
        if len(cal_df) < 1:
            raise ValueError(
                f"Insufficient calibration trades in [{chosen_train_end}, {chosen_cal_end}) ({len(cal_df)} < 1)."
            )

        if verbose:
            print(
                f"[TrustPrice] Split dates: train_end={chosen_train_end} (n={len(train_df)}), "
                f"cal_end={chosen_cal_end} (n={len(cal_df)}), test_n={len(test_df)}, "
                f"synthetic={dataset.is_synthetic}"
            )

        tiers_map = bond_liquidity if bond_liquidity is not None else _infer_liquidity_from_train(dataset.bonds, train_df)
        spread_model = MonotonicSpreadModel(seed=seed).fit(train_df, dataset.bonds)
        sigma_est = SigmaEstimator(seed=seed).fit(train_df, dataset.bonds)
        history = TradeHistoryIndex(all_solved)
        calibrator = SplitConformalCalibrator(sigma_est).calibrate(
            cal_df, dataset.bonds, spread_model, history, tiers_map
        )

        bonds_meta = {
            str(r.bond_id): (float(r.coupon_rate), str(r.bond_type), str(r.day_count))
            for r in dataset.bonds.itertuples(index=False)
        }

        def _extract_X(df: pd.DataFrame) -> np.ndarray:
            X = np.empty((len(df), len(FEATURE_COLUMNS)), dtype=np.float64)
            mkt_cache: dict[date, float] = {}
            for i, r in enumerate(df.itertuples(index=False)):
                bid = str(r.bond_id)
                coupon, btype, dc = bonds_meta[bid]
                r_idx = int(r.rating_idx)
                q = BondQuery(
                    bond_id=bid,
                    as_of_date=r.trade_date,
                    rating=VALID_RATINGS[r_idx],
                    sector=str(r.sector),
                    tenor_years=float(r.tenor_years),
                    coupon_rate=coupon,
                    bond_type=btype,
                    day_count=dc,
                )
                lx, _, _, _, _, _ = _build_ladder_features_for_query(q, spread_model.baseline, history, mkt_cache)
                X[i, :] = lx[r_idx, :]
            return X

        X_train = _extract_X(train_df)
        X_cal = _extract_X(cal_df)
        cal_sigmas = sigma_est.predict_sigma_from_full_features(X_cal)
        cal_widths_90 = np.empty(len(cal_df), dtype=np.float64)
        for i, r in enumerate(cal_df.itertuples(index=False)):
            tier = tiers_map.get(str(r.bond_id), "illiquid")
            q90, _ = calibrator.nested_quantiles_for_tier(tier)[1]
            cal_widths_90[i] = (2.0 * q90 * cal_sigmas[i]) if q90 is not None else np.inf

        min_samples_leaf = int(spread_model.best_params["min_samples_leaf"])
        raw_train_preds = (
            spread_model.model.predict(X_train)
            if spread_model.model is not None
            else np.zeros(len(X_train), dtype=np.float64)
        )
        is_limited_train = (len(train_df) < 4 * min_samples_leaf) or (float(np.std(raw_train_preds)) < 1.0)

        refusal_thresholds = fit_refusal_thresholds(
            X_train=X_train,
            train_sectors=set(train_df["sector"].astype(str).unique()),
            train_issuers=set(train_df["issuer_id"].astype(str).unique()),
            X_cal=X_cal,
            cal_widths_90_bps=cal_widths_90,
            limited_training_data=is_limited_train,
        )

        aci = AdaptiveConformalUpdater()
        aci_state_date = max(daily_curves.keys())
        period_summary: list[dict[str, Any]] = []
        refusal_curve: list[dict[str, Any]] = []

        if not test_df.empty:
            test_preds, _, _, _, _, _ = spread_model.predict_batch(
                [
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
                    for r in test_df.itertuples(index=False)
                ],
                history,
            )
            X_test = _extract_X(test_df)
            test_sigmas = sigma_est.predict_sigma_from_full_features(X_test)
            test_dates = test_df["trade_date"].to_numpy()
            test_actuals = test_df["observed_spread_bps"].to_numpy(dtype=np.float64)
            test_tiers = np.array([tiers_map.get(str(b), "illiquid") for b in test_df["bond_id"]])

            aci_lo90 = np.full(len(test_df), -np.inf, dtype=np.float64)
            aci_hi90 = np.full(len(test_df), np.inf, dtype=np.float64)
            test_decisions = []

            for d in sorted(set(test_dates.tolist())):
                qs_today = {t: aci.current_nested_quantiles(calibrator, t) for t in VALID_LIQUIDITY_TIERS}
                idx_d = np.where(test_dates == d)[0]
                for idx in idx_d:
                    t = str(test_tiers[idx])
                    q90, _ = qs_today[t][1]
                    if q90 is not None:
                        aci_lo90[idx] = test_preds[idx] - q90 * test_sigmas[idx]
                        aci_hi90[idx] = test_preds[idx] + q90 * test_sigmas[idx]
                if d < aci_state_date:
                    for idx in idx_d:
                        act = test_actuals[idx]
                        t = str(test_tiers[idx])
                        for l_idx in range(len(COVERAGE_LEVELS)):
                            q_l, _ = qs_today[t][l_idx]
                            if q_l is None:
                                aci.update(l_idx, False)
                            else:
                                lo_l = test_preds[idx] - q_l * test_sigmas[idx]
                                hi_l = test_preds[idx] + q_l * test_sigmas[idx]
                                aci.update(l_idx, bool(act < lo_l or act > hi_l))

            for idx, r in enumerate(test_df.itertuples(index=False)):
                w90 = float(aci_hi90[idx] - aci_lo90[idx]) if np.isfinite(aci_lo90[idx]) else None
                days_val = float(X_test[idx, FEATURE_COLUMNS.index("days_since_last_bond_trade")])
                dec = evaluate_decision(
                    X_test[idx],
                    sector=str(r.sector),
                    issuer_id=str(r.issuer_id),
                    interval_width_bps=w90,
                    sigma_bps=float(test_sigmas[idx]),
                    staleness_factor=sigma_est.staleness_factor(days_val),
                    thresholds=refusal_thresholds,
                )
                test_decisions.append(dec.decision)

            if market_result is not None:
                period_df, curve_df = summarize_refusal_performance(
                    actual=test_actuals,
                    pred=test_preds,
                    lo_90=aci_lo90,
                    hi_90=aci_hi90,
                    decisions=test_decisions,
                    dates=test_df["trade_date"].tolist(),
                    seed=seed,
                )
                period_summary = period_df.to_dict(orient="records")
                refusal_curve = curve_df.to_dict(orient="records")

        uncertainty_report = evaluate_uncertainty(market_result) if market_result is not None else None
        cal_sources = {
            tier: {lvl: src for lvl, (_, src) in zip(COVERAGE_LEVELS, calibrator.nested_quantiles_for_tier(tier))}
            for tier in VALID_LIQUIDITY_TIERS
        }
        code_hash = compute_code_version_hash()
        data_hash = compute_dataframe_hash(dataset.trades)
        model_hash = compute_model_hash(
            spread_model.best_params,
            sigma_est.staleness_coef,
            cal_sources,
        )

        return cls(
            seed=seed,
            n_bonds=len(dataset.bonds),
            is_synthetic=dataset.is_synthetic,
            train_end_date=chosen_train_end,
            cal_end_date=chosen_cal_end,
            dataset=dataset,
            bond_liquidity=tiers_map,
            bond_specs=bond_specs,
            daily_curves=daily_curves,
            rating_timeline=rating_timeline,
            history=history,
            spread_model=spread_model,
            sigma_estimator=sigma_est,
            calibrator=calibrator,
            aci_updater=aci,
            aci_state_as_of_date=aci_state_date,
            refusal_thresholds=refusal_thresholds,
            uncertainty_report=uncertainty_report,
            refusal_period_summary=period_summary,
            refusal_curve=refusal_curve,
            data_hash=data_hash,
            model_hash=model_hash,
            code_version_hash=code_hash,
            ready=True,
        )

    @classmethod
    def build_from_seed(cls, seed: int = 42, n_bonds: int = 120) -> TrustPriceEngine:
        """Generate synthetic market, train, calibrate, and precompute health metrics."""
        market = generate_synthetic_market(seed=seed, n_bonds=n_bonds)
        return cls.build_from_dataset(
            market.dataset,
            train_end=DEFAULT_TRAIN_END_DATE,
            cal_end=DEFAULT_CAL_END_DATE,
            seed=seed,
            bond_liquidity=market.bond_liquidity,
            market_result=market,
            verbose=False,
        )

    def save_artifact(self, path: Path | None = None) -> Path:
        target = path or Path(os.environ.get("TRUSTPRICE_ARTIFACT_PATH", str(DEFAULT_ARTIFACT_PATH)))
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as f:
            pickle.dump(self, f, protocol=pickle.HIGHEST_PROTOCOL)
        return target

    @classmethod
    def load_or_build(
        cls,
        seed: int = 42,
        n_bonds: int = 120,
        path: Path | None = None,
    ) -> TrustPriceEngine:
        target = path or Path(os.environ.get("TRUSTPRICE_ARTIFACT_PATH", str(DEFAULT_ARTIFACT_PATH)))
        current_code_hash = compute_code_version_hash()
        if target.is_file():
            try:
                with target.open("rb") as f:
                    obj = pickle.load(f)
                if (
                    isinstance(obj, cls)
                    and obj.seed == seed
                    and obj.n_bonds == n_bonds
                    and obj.code_version_hash == current_code_hash
                    and obj.train_end_date == DEFAULT_TRAIN_END_DATE
                    and obj.cal_end_date == DEFAULT_CAL_END_DATE
                    and bool(obj.data_hash)
                    and getattr(obj, "artifact_version", 1) == ARTIFACT_SCHEMA_VERSION
                    and hasattr(obj.refusal_thresholds, "limited_training_data")
                    and isinstance(obj.refusal_thresholds.limited_training_data, bool)
                    and obj.ready
                ):
                    return obj
                LOGGER.warning("TrustPrice artifact %s failed metadata/hash check; rebuilding.", target)
            except Exception as exc:
                LOGGER.warning("Failed to load TrustPrice artifact %s (%s); rebuilding.", target, exc)
        engine = cls.build_from_seed(seed=seed, n_bonds=n_bonds)
        engine.save_artifact(target)
        return engine

    def _resolve_curve(self, as_of_date: date) -> tuple[ZeroCurve, int]:
        """Resolve curve <= as_of_date within [min_curve_date, max_curve_date] and return gap days."""
        max_curve_date = max(self.daily_curves.keys())
        if as_of_date > max_curve_date:
            raise ValueError(
                f"as_of_date ({as_of_date}) is beyond the last available curve date ({max_curve_date})."
            )
        if as_of_date in self.daily_curves:
            return self.daily_curves[as_of_date], 0
        prior_dates = [d for d in self.daily_curves if d <= as_of_date]
        if not prior_dates:
            raise ValueError(f"No government curve available on or before {as_of_date}")
        latest = max(prior_dates)
        return self.daily_curves[latest], (as_of_date - latest).days

    def valuate(
        self,
        *,
        bond_spec: BondSpec,
        sector: str,
        issuer_id: str,
        rating: str,
        liquidity_tier: str = "semi_liquid",
        as_of_date: date | None = None,
        method: str = "conformal_aci",
        interval_level: float = 0.90,
        spread_shock_bps: float = 0.0,
        staleness_days_override: float | None = None,
    ) -> ValuationPassport:
        """Valuate a single bond and return a deterministic ValuationPassport."""
        if rating not in RATING_TO_INT:
            raise ValueError(f"Invalid rating '{rating}'. Expected one of {VALID_RATINGS}")
        if liquidity_tier not in VALID_LIQUIDITY_TIERS:
            raise ValueError(f"Invalid liquidity_tier '{liquidity_tier}'")
        if method not in ("conformal_aci", "conformal_static"):
            raise ValueError("method must be 'conformal_aci' or 'conformal_static'")
        if interval_level not in COVERAGE_LEVELS:
            raise ValueError(f"interval_level must be one of {COVERAGE_LEVELS}")

        val_date = as_of_date or self.aci_state_as_of_date
        if val_date < self.cal_end_date:
            raise ValueError(
                f"as_of_date ({val_date}) is earlier than calibration end ({self.cal_end_date}); "
                "serving earlier dates would leak future training/calibration data."
            )
        if method == "conformal_aci" and val_date != self.aci_state_as_of_date:
            raise ValueError(
                f"conformal_aci state is frozen at {self.aci_state_as_of_date}; "
                f"cannot serve as_of_date={val_date} without future/missing outcomes. "
                "Use method='conformal_static' for historical dates."
            )

        if val_date < bond_spec.issue_date or val_date >= bond_spec.maturity_date:
            raise ValueError(
                f"as_of_date ({val_date}) must be in [issue_date={bond_spec.issue_date}, "
                f"maturity_date={bond_spec.maturity_date})"
            )

        if not math.isfinite(spread_shock_bps):
            raise ValueError("spread_shock_bps must be finite")

        curve, curve_gap_days = self._resolve_curve(val_date)
        tenor_years = (bond_spec.maturity_date - val_date).days / 365.0
        query = BondQuery(
            bond_id=bond_spec.bond_id,
            as_of_date=val_date,
            rating=rating,
            sector=sector,
            tenor_years=tenor_years,
            coupon_rate=bond_spec.coupon_rate,
            bond_type=bond_spec.bond_type.value,
            day_count=bond_spec.day_count.value,
        )
        pred = self.spread_model.predict(query, self.history)
        mkt_cache: dict[date, float] = {}
        lx, _, _, _, _, _ = _build_ladder_features_for_query(
            query, self.spread_model.baseline, self.history, mkt_cache
        )
        x_row = lx[RATING_TO_INT[rating], :].copy()
        days_idx = FEATURE_COLUMNS.index("days_since_last_bond_trade")
        if staleness_days_override is not None:
            if not math.isfinite(staleness_days_override) or staleness_days_override < 0.0:
                raise ValueError("staleness_days_override must be finite and >= 0")
            x_row[days_idx] = float(staleness_days_override)

        sigma = float(self.sigma_estimator.predict_sigma_from_full_features(x_row.reshape(1, -1))[0])
        stale_factor = self.sigma_estimator.staleness_factor(float(x_row[days_idx]))
        point_spread = pred.ml_spread_bps + spread_shock_bps

        if method == "conformal_aci":
            nested_qs = self.aci_updater.current_nested_quantiles(self.calibrator, liquidity_tier)
        else:
            nested_qs = self.calibrator.nested_quantiles_for_tier(liquidity_tier)

        intervals: list[IntervalSummary] = []
        selected_width: float | None = None
        for lvl, (q_val, src) in zip(COVERAGE_LEVELS, nested_qs):
            if q_val is None:
                intervals.append(
                    IntervalSummary(
                        level=lvl,
                        spread_lower_bps=None,
                        spread_upper_bps=None,
                        price_lower=None,
                        price_upper=None,
                        status="INSUFFICIENT_CALIBRATION",
                        calibration_source=src,
                    )
                )
                if lvl == interval_level:
                    selected_width = None
            else:
                sp_lo = point_spread - q_val * sigma
                sp_hi = point_spread + q_val * sigma
                _, p_lo, p_hi = spread_bounds_to_price_bounds(
                    bond_spec, curve, val_date, point_spread, sp_lo, sp_hi
                )
                intervals.append(
                    IntervalSummary(
                        level=lvl,
                        spread_lower_bps=round(sp_lo, 4),
                        spread_upper_bps=round(sp_hi, 4),
                        price_lower=round(p_lo, 4) if p_lo is not None else None,
                        price_upper=round(p_hi, 4) if p_hi is not None else None,
                        status="OK",
                        calibration_source=src,
                    )
                )
                if lvl == interval_level:
                    selected_width = sp_hi - sp_lo

        pr = price_from_spread(bond_spec, curve, val_date, point_spread)
        mod_dur = modified_duration(bond_spec, curve, val_date, point_spread)
        bond_dv01 = dv01(bond_spec, curve, val_date, point_spread)

        dec = evaluate_decision(
            x_row=x_row,
            sector=sector,
            issuer_id=issuer_id,
            interval_width_bps=selected_width,
            sigma_bps=sigma,
            staleness_factor=stale_factor,
            thresholds=self.refusal_thresholds,
            curve_gap_days=curve_gap_days,
            max_curve_gap_days=MAX_CURVE_GAP_DAYS,
        )

        comps = [
            ComparableInfo(
                bond_id=c.bond_id,
                trade_date=c.trade_date,
                observed_spread_bps=round(c.observed_spread_bps, 4),
                adjusted_spread_bps=round(c.adjusted_spread_bps, 4),
                weight=round(c.weight, 6),
            )
            for c in pred.baseline.top_comparables
        ]

        return ValuationPassport(
            bond_id=bond_spec.bond_id,
            as_of_date=val_date,
            aci_state_as_of_date=self.aci_state_as_of_date,
            train_end_date=self.train_end_date,
            cal_end_date=self.cal_end_date,
            method=method,
            interval_level=interval_level,
            is_synthetic_data=self.is_synthetic,
            inputs={
                "bond_type": bond_spec.bond_type.value,
                "issue_date": bond_spec.issue_date.isoformat(),
                "maturity_date": bond_spec.maturity_date.isoformat(),
                "coupon_rate": bond_spec.coupon_rate,
                "frequency": bond_spec.frequency,
                "day_count": bond_spec.day_count.value,
                "face_value": bond_spec.face_value,
                "sector": sector,
                "issuer_id": issuer_id,
                "rating": rating,
                "liquidity_tier": liquidity_tier,
                "spread_shock_bps": spread_shock_bps,
            },
            point_spread_bps=round(point_spread, 4),
            baseline_spread_bps=round(pred.baseline.spread_bps + spread_shock_bps, 4),
            point_clean_price=round(pr.clean_price, 4),
            point_dirty_price=round(pr.dirty_price, 4),
            accrued_interest=round(pr.accrued_interest, 4),
            modified_duration=round(mod_dur, 4),
            dv01=round(bond_dv01, 6),
            price_status=dec.price_status,
            decision=dec.decision.value,
            reason_codes=list(dec.reason_codes),
            plain_reason=dec.plain_reason,
            intervals=intervals,
            comparables=comps,
            width_drivers=dec.width_drivers,
            data_hash=self.data_hash,
            model_hash=self.model_hash,
            code_version_hash=self.code_version_hash,
        )

    def valuate_existing_bond(
        self,
        bond_id: str,
        as_of_date: date | None = None,
        method: str = "conformal_aci",
        interval_level: float = 0.90,
    ) -> ValuationPassport:
        """Valuate a bond from the loaded dataset using its point-in-time rating."""
        if bond_id not in self.bond_specs:
            raise ValueError(f"Unknown bond_id '{bond_id}'")
        val_date = as_of_date or self.aci_state_as_of_date
        row = self.dataset.bonds.loc[self.dataset.bonds["bond_id"] == bond_id].iloc[0]
        pit_rating = point_in_time_rating(bond_id, val_date, str(row["rating"]), self.rating_timeline)
        tier = self.bond_liquidity.get(bond_id, "semi_liquid")
        return self.valuate(
            bond_spec=self.bond_specs[bond_id],
            sector=str(row["sector"]),
            issuer_id=str(row["issuer_id"]),
            rating=pit_rating,
            liquidity_tier=tier,
            as_of_date=val_date,
            method=method,
            interval_level=interval_level,
        )

    def run_stress_scenario(
        self,
        bond_id: str,
        spread_shock_bps: float = 0.0,
        rating_downgrade_steps: int = 0,
        staleness_days_override: float | None = None,
        as_of_date: date | None = None,
        method: str = "conformal_aci",
        interval_level: float = 0.90,
    ) -> dict[str, Any]:
        """Run a non-mutating before/after stress scenario on a bond."""
        if rating_downgrade_steps < 0 or rating_downgrade_steps > 5:
            raise ValueError("rating_downgrade_steps must be between 0 and 5")

        val_date = as_of_date or self.aci_state_as_of_date
        before = self.valuate_existing_bond(
            bond_id=bond_id, as_of_date=val_date, method=method, interval_level=interval_level
        )
        row = self.dataset.bonds.loc[self.dataset.bonds["bond_id"] == bond_id].iloc[0]
        base_rating = point_in_time_rating(bond_id, val_date, str(row["rating"]), self.rating_timeline)
        new_rating_idx = min(RATING_TO_INT[base_rating] + rating_downgrade_steps, len(VALID_RATINGS) - 1)
        new_rating = VALID_RATINGS[new_rating_idx]
        tier = self.bond_liquidity.get(bond_id, "semi_liquid")

        after = self.valuate(
            bond_spec=self.bond_specs[bond_id],
            sector=str(row["sector"]),
            issuer_id=str(row["issuer_id"]),
            rating=new_rating,
            liquidity_tier=tier,
            as_of_date=val_date,
            method=method,
            interval_level=interval_level,
            spread_shock_bps=spread_shock_bps,
            staleness_days_override=staleness_days_override,
        )

        assumptions = [
            "Stored market data, model weights, and ACI state are never modified by stress scenarios.",
            f"Additive spread shock ({spread_shock_bps:+.1f} bps) shifts point spread and interval bounds before curve re-pricing.",
            f"Rating shifted by +{rating_downgrade_steps} notch(es) from {base_rating} to {new_rating}, recomputing monotonic features.",
            (
                f"Days since last trade overridden to {staleness_days_override:.1f} days for staleness scaling."
                if staleness_days_override is not None
                else "Days since last trade uses actual point-in-time trade history."
            ),
        ]
        return {"before": before.model_dump(), "after": after.model_dump(), "assumptions": assumptions}

    def evaluate_batch_csv(self, csv_text: str, max_rows: int = MAX_BATCH_ROWS) -> tuple[list[ValuationPassport], list[RowError]]:
        """Parse and valuate a batch CSV, enforcing row limit and returning row-level errors."""
        reader = csv.DictReader(io.StringIO(csv_text))
        required = {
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
        }
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            missing = sorted(required - set(reader.fieldnames or []))
            return [], [RowError(table="batch", row_number=0, field=",".join(missing), reason="Missing required column(s)")]

        passports: list[ValuationPassport] = []
        errors: list[RowError] = []

        for idx, row in enumerate(reader, start=1):
            if idx > max_rows:
                errors.append(
                    RowError(table="batch", row_number=idx, field="row", reason=f"Exceeds max_rows limit ({max_rows})")
                )
                break
            try:
                spec = BondSpec(
                    bond_id=(row["bond_id"] or "").strip(),
                    bond_type=BondType((row["bond_type"] or "").strip()),
                    issue_date=date.fromisoformat((row["issue_date"] or "").strip()),
                    maturity_date=date.fromisoformat((row["maturity_date"] or "").strip()),
                    coupon_rate=float((row["coupon_rate"] or "").strip()),
                    frequency=int((row["frequency"] or "").strip()),
                    day_count=DayCountConvention((row["day_count"] or "").strip()),
                    face_value=float((row["face_value"] or "").strip()),
                )
                as_of_raw = (row.get("as_of_date") or "").strip()
                val_date = date.fromisoformat(as_of_raw) if as_of_raw else self.aci_state_as_of_date
                method = (row.get("method") or "conformal_aci").strip() or "conformal_aci"
                tier = (row.get("liquidity_tier") or "semi_liquid").strip() or "semi_liquid"
                lvl_raw = (row.get("interval_level") or "").strip()
                lvl = float(lvl_raw) if lvl_raw else 0.90

                passport = self.valuate(
                    bond_spec=spec,
                    sector=(row["sector"] or "").strip(),
                    issuer_id=(row["issuer_id"] or "").strip(),
                    rating=(row["rating"] or "").strip(),
                    liquidity_tier=tier,
                    as_of_date=val_date,
                    method=method,
                    interval_level=lvl,
                )
                passports.append(passport)
            except Exception as exc:
                errors.append(RowError(table="batch", row_number=idx, field="row", reason=str(exc)))

        return passports, errors
