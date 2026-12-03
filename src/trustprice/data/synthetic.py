"""Seeded 2-year synthetic bond market generator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from trustprice.bonds.curve import ZeroCurve
from trustprice.bonds.daycount import DayCountConvention, year_fraction
from trustprice.bonds.schedule import BondSpec, BondType, CashFlow, generate_cash_flows
from trustprice.data.schema import (
    BONDS_REQUIRED_COLUMNS,
    CURVES_REQUIRED_COLUMNS,
    RATING_EVENTS_REQUIRED_COLUMNS,
    RATING_TO_INT,
    TRADES_REQUIRED_COLUMNS,
    VALID_RATINGS,
    VALID_SECTORS,
    MarketDataset,
)
from trustprice.data.splits import (
    START_DATE,
    STRESS_END_DAY_IDX,
    STRESS_START_DAY_IDX,
    TOTAL_DAYS,
    TRAIN_END_DAY_IDX,
    get_point_in_time_rating,
)

CURVE_TENORS: tuple[float, ...] = (0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0)

SECTOR_SPREAD_BPS: dict[str, float] = {
    "Financials": -8.0,
    "Utilities": -4.0,
    "Industrials": 0.0,
    "Energy": 12.0,
    "Tech": 6.0,
}

LIQUIDITY_BASE_BPS: dict[str, float] = {
    "liquid": 0.0,
    "semi_liquid": 14.0,
    "illiquid": 38.0,
}

LIQUIDITY_TRADE_PROB: dict[str, float] = {
    "liquid": 0.35,
    "semi_liquid": 0.08,
    "illiquid": 0.015,
}

LIQUIDITY_NOISE_STD_BPS: dict[str, float] = {
    "liquid": 4.0,
    "semi_liquid": 12.0,
    "illiquid": 28.0,
}


@dataclass(frozen=True)
class SyntheticMarketResult:
    """Container separating observable MarketDataset from hidden evaluation_truth."""

    dataset: MarketDataset
    evaluation_truth: pd.DataFrame
    bond_liquidity: dict[str, str]
    seed: int
    stress_regime: bool


def _fast_clean_price_from_flows(
    bond: BondSpec,
    flows: list[CashFlow],
    curve: ZeroCurve,
    settlement_date: date,
    spread_bps: float,
) -> float:
    """Fast equivalent of price_from_spread(...).clean_price using precomputed CashFlows."""
    spread = spread_bps / 10000.0
    dirty = 0.0
    accrued = 0.0
    is_zero = bond.bond_type == BondType.ZERO

    for cf in flows:
        if cf.pay_date > settlement_date:
            t_years = (cf.pay_date - settlement_date).days / 365.0
            r = curve.zero_rate(t_years)
            dirty += cf.total_amount * math.exp(-(r + spread) * t_years)
            if not is_zero and cf.period_start < settlement_date < cf.pay_date:
                yf = year_fraction(cf.period_start, settlement_date, bond.day_count)
                accrued = cf.outstanding_principal * bond.coupon_rate * yf

    return dirty - accrued


def _compute_hidden_true_spread(
    rating_idx: int,
    sector: str,
    tenor_years: float,
    issuer_effect: float,
    liquidity_tier: str,
    market_factor: float,
) -> float:
    """Compute hidden true spread (bps). Never exposed to models."""
    base = 35.0 + 22.0 * rating_idx + 6.5 * (rating_idx ** 2)
    sector_adj = SECTOR_SPREAD_BPS[sector]
    tenor_term = 14.0 * math.log1p(tenor_years) + 1.8 * rating_idx * math.sqrt(tenor_years)
    liq_base = LIQUIDITY_BASE_BPS[liquidity_tier]

    m_pos = max(market_factor, 0.0)
    market_widening = (18.0 + 6.0 * rating_idx) * m_pos
    liq_interaction = 0.35 * m_pos * liq_base

    raw = base + sector_adj + tenor_term + issuer_effect + liq_base + market_widening + liq_interaction
    return max(10.0, raw)


def generate_synthetic_market(
    seed: int = 42,
    n_bonds: int = 120,
    stress_regime: bool = False,
) -> SyntheticMarketResult:
    """Generate a seeded 2-year synthetic bond market with sparse trades and hidden truth."""
    if n_bonds < 10:
        raise ValueError(f"n_bonds must be at least 10, got {n_bonds}")

    ss = np.random.SeedSequence(seed)
    s_bonds, s_ratings, s_curves, s_market, s_trades, s_noise = ss.spawn(6)
    rng_bonds = np.random.default_rng(s_bonds)
    rng_ratings = np.random.default_rng(s_ratings)
    rng_curves = np.random.default_rng(s_curves)
    rng_market = np.random.default_rng(s_market)
    rng_trades = np.random.default_rng(s_trades)
    rng_noise = np.random.default_rng(s_noise)

    end_date = START_DATE + timedelta(days=TOTAL_DAYS - 1)
    biz_days: list[date] = [ts.date() for ts in pd.bdate_range(start=START_DATE, end=end_date)]

    # 1. Bond universe (independent of stress_regime)
    n_issuers = max(20, n_bonds // 5)
    issuer_ids = [f"ISS-{i:03d}" for i in range(n_issuers)]
    issuer_effects = {iid: float(rng_bonds.normal(0.0, 12.0)) for iid in issuer_ids}
    n_cold_start = max(2, round(0.15 * n_issuers))
    cold_start_issuers = set(rng_bonds.choice(issuer_ids, size=n_cold_start, replace=False).tolist())

    tiers = rng_bonds.choice(
        ["liquid", "semi_liquid", "illiquid"],
        size=n_bonds,
        p=[0.35, 0.35, 0.30],
    ).tolist()

    never_traded_count = max(1, round(0.10 * n_bonds))
    illiquid_indices = [i for i, t in enumerate(tiers) if t in ("illiquid", "semi_liquid")]
    if len(illiquid_indices) < never_traded_count:
        illiquid_indices = list(range(n_bonds))
    never_traded_indices = set(
        rng_bonds.choice(illiquid_indices, size=never_traded_count, replace=False).tolist()
    )

    bonds_rows: list[dict[str, object]] = []
    bond_specs: dict[str, BondSpec] = {}
    bond_flows: dict[str, list[CashFlow]] = {}
    bond_meta: dict[str, dict[str, object]] = {}
    bond_liquidity: dict[str, str] = {}

    day_counts = [
        DayCountConvention.ACT_365F,
        DayCountConvention.THIRTY_360,
        DayCountConvention.ACT_ACT_ISDA,
    ]
    rating_probs = [0.10, 0.18, 0.28, 0.24, 0.13, 0.07]

    for i in range(n_bonds):
        bond_id = f"BOND-{i:04d}"
        issuer_id = issuer_ids[i % n_issuers]
        sector = str(rng_bonds.choice(VALID_SECTORS))
        rating = str(rng_bonds.choice(VALID_RATINGS, p=rating_probs))
        btype_str = str(rng_bonds.choice(["fixed", "zero", "amortising"], p=[0.75, 0.15, 0.10]))
        btype = BondType(btype_str)
        dc = day_counts[int(rng_bonds.integers(0, len(day_counts)))]

        # ~80% issued before window start, ~20% issued in year 1
        if rng_bonds.random() < 0.80:
            issue_dt = START_DATE - timedelta(days=int(rng_bonds.integers(60, 1095)))
        else:
            issue_dt = START_DATE + timedelta(days=int(rng_bonds.integers(15, 320)))

        # ~15% maturing inside the 2-year window, ~85% maturing after
        if rng_bonds.random() < 0.15:
            mat_dt = START_DATE + timedelta(days=int(rng_bonds.integers(240, TOTAL_DAYS - 30)))
            if mat_dt <= issue_dt + timedelta(days=90):
                mat_dt = issue_dt + timedelta(days=365)
        else:
            mat_dt = end_date + timedelta(days=int(rng_bonds.integers(180, 3285)))

        if btype == BondType.ZERO:
            freq = 0
            coupon = 0.0
        else:
            freq = int(rng_bonds.choice([1, 2]))
            coupon = round(float(rng_bonds.uniform(0.035, 0.085)), 4)

        spec = BondSpec(
            bond_id=bond_id,
            bond_type=btype,
            issue_date=issue_dt,
            maturity_date=mat_dt,
            coupon_rate=coupon,
            frequency=freq,
            day_count=dc,
            face_value=100.0,
        )
        bond_specs[bond_id] = spec
        bond_flows[bond_id] = generate_cash_flows(spec)
        tier = str(tiers[i])
        bond_liquidity[bond_id] = tier
        bond_meta[bond_id] = {
            "sector": sector,
            "issuer_id": issuer_id,
            "issuer_effect": issuer_effects[issuer_id],
            "initial_rating": rating,
            "liquidity_tier": tier,
            "is_never_traded": i in never_traded_indices,
            "is_cold_start_issuer": issuer_id in cold_start_issuers,
        }
        bonds_rows.append(
            {
                "bond_id": bond_id,
                "bond_type": btype.value,
                "issue_date": issue_dt,
                "maturity_date": mat_dt,
                "coupon_rate": coupon,
                "frequency": freq,
                "day_count": dc.value,
                "face_value": 100.0,
                "sector": sector,
                "issuer_id": issuer_id,
                "rating": rating,
            }
        )

    # 2. Rating change events (independent of stress_regime)
    rating_events_rows: list[dict[str, object]] = []
    for bond_id, meta in bond_meta.items():
        if rng_ratings.random() < 0.15:
            spec = bond_specs[bond_id]
            min_dt = max(START_DATE + timedelta(days=30), spec.issue_date + timedelta(days=15))
            max_dt = min(end_date - timedelta(days=15), spec.maturity_date - timedelta(days=15))
            eligible_days = [d for d in biz_days if min_dt <= d <= max_dt]
            if eligible_days:
                ann_dt = eligible_days[int(rng_ratings.integers(0, len(eligible_days)))]
                cur_idx = RATING_TO_INT[str(meta["initial_rating"])]
                step = int(rng_ratings.choice([-1, 1], p=[0.35, 0.65]))
                new_idx = min(max(cur_idx + step, 0), len(VALID_RATINGS) - 1)
                if new_idx != cur_idx:
                    rating_events_rows.append(
                        {
                            "bond_id": bond_id,
                            "announced_date": ann_dt,
                            "new_rating": VALID_RATINGS[new_idx],
                        }
                    )

    rating_events_df = pd.DataFrame(rating_events_rows, columns=list(RATING_EVENTS_REQUIRED_COLUMNS))
    rating_timeline: dict[str, list[tuple[date, str]]] = {}
    for row in rating_events_rows:
        bid = str(row["bond_id"])
        rating_timeline.setdefault(bid, []).append((row["announced_date"], str(row["new_rating"])))  # type: ignore[arg-type]
    for bid in rating_timeline:
        rating_timeline[bid].sort(key=lambda x: x[0])

    # 3. Government zero curves on business days
    curves_rows: list[dict[str, object]] = []
    daily_curves: dict[date, ZeroCurve] = {}
    level = 0.038
    slope = 0.012
    for d in biz_days:
        level = 0.995 * level + 0.005 * 0.038 + float(rng_curves.normal(0.0, 0.0004))
        slope = 0.990 * slope + 0.010 * 0.012 + float(rng_curves.normal(0.0, 0.0003))
        rates = tuple(round(level + slope * (1.0 - math.exp(-0.5 * tau)), 6) for tau in CURVE_TENORS)
        daily_curves[d] = ZeroCurve(tenors_years=CURVE_TENORS, zero_rates=rates)
        for tau, r in zip(CURVE_TENORS, rates):
            curves_rows.append({"curve_date": d, "tenor_years": tau, "zero_rate": r})

    # 4. Market factor & daily truth + sparse trades
    trades_rows: list[dict[str, object]] = []
    truth_rows: list[dict[str, object]] = []
    m_prev = 0.0
    mu_prev = 0.0
    trade_counter = 0

    for d in biz_days:
        day_idx = (d - START_DATE).days
        is_stress_day = stress_regime or (STRESS_START_DAY_IDX <= day_idx <= STRESS_END_DAY_IDX)
        mu_t = 1.8 if is_stress_day else 0.0
        eps_std = 0.55 if is_stress_day else 0.28
        m_t = mu_t + 0.94 * (m_prev - mu_prev) + float(rng_market.normal(0.0, eps_std))
        m_prev, mu_prev = m_t, mu_t

        curve = daily_curves[d]

        for bond_id, spec in bond_specs.items():
            if not (spec.issue_date <= d < spec.maturity_date):
                continue

            meta = bond_meta[bond_id]
            pit_rating = str(meta["initial_rating"])
            for ann_dt, new_r in rating_timeline.get(bond_id, ()):
                if ann_dt <= d:
                    pit_rating = new_r
                else:
                    break
            r_idx = RATING_TO_INT[pit_rating]
            tenor_years = (spec.maturity_date - d).days / 365.0
            tier = str(meta["liquidity_tier"])

            true_spread = _compute_hidden_true_spread(
                rating_idx=r_idx,
                sector=str(meta["sector"]),
                tenor_years=tenor_years,
                issuer_effect=float(meta["issuer_effect"]),
                liquidity_tier=tier,
                market_factor=m_t,
            )
            true_clean = _fast_clean_price_from_flows(
                spec, bond_flows[bond_id], curve, d, true_spread
            )

            truth_rows.append(
                {
                    "bond_id": bond_id,
                    "as_of_date": d,
                    "true_spread_bps": true_spread,
                    "true_clean_price": true_clean,
                    "liquidity_tier": tier,
                    "is_never_traded": bool(meta["is_never_traded"]),
                    "is_cold_start_issuer": bool(meta["is_cold_start_issuer"]),
                    "is_stress_day": is_stress_day,
                }
            )

            if meta["is_never_traded"]:
                continue
            if meta["is_cold_start_issuer"] and day_idx < TRAIN_END_DAY_IDX:
                continue

            if rng_trades.random() < LIQUIDITY_TRADE_PROB[tier]:
                noise_std = LIQUIDITY_NOISE_STD_BPS[tier] * (1.8 if is_stress_day else 1.0)
                noise = float(rng_noise.normal(0.0, noise_std))
                outlier = 0.0
                if rng_noise.random() < 0.025:
                    sign = 1.0 if rng_noise.random() < 0.5 else -1.0
                    outlier = sign * float(rng_noise.uniform(60.0, 180.0))

                obs_spread = max(5.0, true_spread + noise + outlier)
                obs_clean = _fast_clean_price_from_flows(
                    spec, bond_flows[bond_id], curve, d, obs_spread
                )
                volume = round(float(rng_trades.lognormal(mean=13.5, sigma=0.8)), 2)
                trade_counter += 1
                trades_rows.append(
                    {
                        "trade_id": f"TRD-{trade_counter:06d}",
                        "bond_id": bond_id,
                        "trade_date": d,
                        "clean_price": round(obs_clean, 6),
                        "volume": volume,
                    }
                )

    dataset = MarketDataset(
        bonds=pd.DataFrame(bonds_rows, columns=list(BONDS_REQUIRED_COLUMNS)),
        trades=pd.DataFrame(trades_rows, columns=list(TRADES_REQUIRED_COLUMNS)),
        curves=pd.DataFrame(curves_rows, columns=list(CURVES_REQUIRED_COLUMNS)),
        rating_events=rating_events_df,
        is_synthetic=True,
    )
    evaluation_truth = pd.DataFrame(truth_rows)

    return SyntheticMarketResult(
        dataset=dataset,
        evaluation_truth=evaluation_truth,
        bond_liquidity=bond_liquidity,
        seed=seed,
        stress_regime=stress_regime,
    )
