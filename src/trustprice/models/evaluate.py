"""Walk-forward evaluation comparing Baseline vs. ML spread models."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from trustprice.data.splits import (
    DEFAULT_CAL_END_DATE,
    DEFAULT_TRAIN_END_DATE,
    START_DATE,
    STRESS_END_DAY_IDX,
    STRESS_START_DAY_IDX,
)
from trustprice.data.synthetic import SyntheticMarketResult
from trustprice.models.features import (
    TradeHistoryIndex,
    build_bond_specs,
    build_daily_curves,
    build_rating_timeline,
    point_in_time_rating,
    solve_observed_trade_spreads,
)
from trustprice.models.ml_model import BondQuery, MonotonicSpreadModel


@dataclass(frozen=True)
class EvaluationReport:
    """Complete walk-forward evaluation report for one seed."""

    seed: int
    failed_solver_trades: int
    train_time_sec: float
    obs_inference_time_sec: float
    truth_inference_time_sec: float
    ml_isotonic_changed_rate_obs: float
    ml_isotonic_changed_rate_truth: float
    baseline_isotonic_changed_rate_truth: float
    obs_metrics: pd.DataFrame
    truth_metrics: pd.DataFrame
    ml_losses: list[str]


def _compute_metrics_table(
    df: pd.DataFrame,
    target_col: str,
    groups: list[tuple[str, pd.Series]],
) -> pd.DataFrame:
    """Compute n, MAE, MedAE, RMSE, and signed bias for Baseline and ML on identical rows."""
    rows: list[dict[str, object]] = []
    for name, mask in groups:
        sub = df.loc[mask]
        n = len(sub)
        if n == 0:
            continue
        actual = sub[target_col].to_numpy(dtype=np.float64)
        for model_name, pred_col in (("baseline", "baseline_pred"), ("ml", "ml_pred")):
            pred = sub[pred_col].to_numpy(dtype=np.float64)
            err = pred - actual
            abs_err = np.abs(err)
            rows.append(
                {
                    "group": name,
                    "model": model_name,
                    "n": n,
                    "mae": round(float(np.mean(abs_err)), 2),
                    "medae": round(float(np.median(abs_err)), 2),
                    "rmse": round(float(np.sqrt(np.mean(err ** 2))), 2),
                    "bias": round(float(np.mean(err)), 2),
                }
            )
    return pd.DataFrame(rows)


def evaluate_spread_models(market: SyntheticMarketResult) -> EvaluationReport:
    """Fit on train only, then evaluate frozen models walk-forward on test trades and all test truth."""
    dataset = market.dataset
    bond_specs = build_bond_specs(dataset.bonds)
    daily_curves = build_daily_curves(dataset.curves)
    rating_timeline = build_rating_timeline(dataset.rating_events)

    solved = solve_observed_trade_spreads(
        dataset, bond_specs=bond_specs, daily_curves=daily_curves, rating_timeline=rating_timeline
    )
    all_solved = solved.trades

    train_solved = all_solved[all_solved["trade_date"] < DEFAULT_TRAIN_END_DATE].reset_index(drop=True)
    test_solved = all_solved[all_solved["trade_date"] >= DEFAULT_CAL_END_DATE].reset_index(drop=True)

    t0 = time.perf_counter()
    model = MonotonicSpreadModel(seed=market.seed).fit(train_solved, dataset.bonds)
    train_time = time.perf_counter() - t0

    # Walk-forward history: model is frozen; features at date d only see trades < d.
    history = TradeHistoryIndex(all_solved)

    bonds_meta = {
        str(r.bond_id): (
            float(r.coupon_rate),
            str(r.bond_type),
            str(r.day_count),
            str(r.sector),
            str(r.rating),
        )
        for r in dataset.bonds.itertuples(index=False)
    }

    # 1. Score on observed test trade spreads
    obs_queries = [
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
        for r in test_solved.itertuples(index=False)
    ]
    t_obs0 = time.perf_counter()
    ml_obs, _, ml_chg_obs, base_obs, _, _ = model.predict_batch(obs_queries, history)
    obs_time = time.perf_counter() - t_obs0

    cold_bonds = set(
        market.evaluation_truth.loc[market.evaluation_truth["is_cold_start_issuer"], "bond_id"]
    )
    obs_df = test_solved.copy()
    obs_df["ml_pred"] = ml_obs
    obs_df["baseline_pred"] = base_obs
    obs_df["liquidity_tier"] = obs_df["bond_id"].map(market.bond_liquidity)
    obs_df["is_cold_start"] = obs_df["bond_id"].isin(cold_bonds)
    obs_df["is_stress"] = obs_df["trade_date"].apply(
        lambda d: STRESS_START_DAY_IDX <= (d - START_DATE).days <= STRESS_END_DAY_IDX
    )

    obs_groups = [
        ("overall", pd.Series(True, index=obs_df.index)),
        ("liquid", obs_df["liquidity_tier"] == "liquid"),
        ("semi_liquid", obs_df["liquidity_tier"] == "semi_liquid"),
        ("illiquid", obs_df["liquidity_tier"] == "illiquid"),
        ("cold_start", obs_df["is_cold_start"]),
        ("normal", ~obs_df["is_stress"]),
        ("stress", obs_df["is_stress"]),
    ]
    obs_metrics = _compute_metrics_table(obs_df, "observed_spread_bps", obs_groups)

    # 2. Score on ALL active test bond-days against hidden evaluation_truth
    test_truth = market.evaluation_truth[
        market.evaluation_truth["as_of_date"] >= DEFAULT_CAL_END_DATE
    ].reset_index(drop=True)

    truth_queries: list[BondQuery] = []
    for r in test_truth.itertuples(index=False):
        bid = str(r.bond_id)
        d = r.as_of_date
        coupon, btype, dc, sector, init_rating = bonds_meta[bid]
        pit_r = point_in_time_rating(bid, d, init_rating, rating_timeline)
        tenor = (bond_specs[bid].maturity_date - d).days / 365.0
        truth_queries.append(
            BondQuery(
                bond_id=bid,
                as_of_date=d,
                rating=pit_r,
                sector=sector,
                tenor_years=tenor,
                coupon_rate=coupon,
                bond_type=btype,
                day_count=dc,
            )
        )

    t_tr0 = time.perf_counter()
    ml_tr, _, ml_chg_tr, base_tr, _, base_chg_tr = model.predict_batch(truth_queries, history)
    truth_time = time.perf_counter() - t_tr0

    tr_df = test_truth.copy()
    tr_df["ml_pred"] = ml_tr
    tr_df["baseline_pred"] = base_tr

    truth_groups = [
        ("overall", pd.Series(True, index=tr_df.index)),
        ("liquid", tr_df["liquidity_tier"] == "liquid"),
        ("semi_liquid", tr_df["liquidity_tier"] == "semi_liquid"),
        ("illiquid", tr_df["liquidity_tier"] == "illiquid"),
        ("never_traded", tr_df["is_never_traded"]),
        ("cold_start", tr_df["is_cold_start_issuer"]),
        ("normal", ~tr_df["is_stress_day"]),
        ("stress", tr_df["is_stress_day"]),
    ]
    truth_metrics = _compute_metrics_table(tr_df, "true_spread_bps", truth_groups)

    ml_losses: list[str] = []
    for target_label, tbl in (("observed", obs_metrics), ("truth", truth_metrics)):
        piv = tbl.pivot(index="group", columns="model", values=["mae", "rmse"])
        for grp in piv.index:
            if piv.loc[grp, ("mae", "ml")] > piv.loc[grp, ("mae", "baseline")]:
                ml_losses.append(
                    f"{target_label}/{grp}: ML MAE {piv.loc[grp, ('mae', 'ml')]:.2f} > "
                    f"Baseline {piv.loc[grp, ('mae', 'baseline')]:.2f}"
                )

    return EvaluationReport(
        seed=market.seed,
        failed_solver_trades=solved.failed_count,
        train_time_sec=train_time,
        obs_inference_time_sec=obs_time,
        truth_inference_time_sec=truth_time,
        ml_isotonic_changed_rate_obs=float(np.mean(ml_chg_obs)) if len(ml_chg_obs) else 0.0,
        ml_isotonic_changed_rate_truth=float(np.mean(ml_chg_tr)) if len(ml_chg_tr) else 0.0,
        baseline_isotonic_changed_rate_truth=float(np.mean(base_chg_tr)) if len(base_chg_tr) else 0.0,
        obs_metrics=obs_metrics,
        truth_metrics=truth_metrics,
        ml_losses=ml_losses,
    )
