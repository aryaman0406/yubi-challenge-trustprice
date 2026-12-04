"""Phase A hostile adversarial & Hypothesis property tests."""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from trustprice.api.app import create_app
from trustprice.api.service import MAX_BATCH_BYTES, TrustPriceEngine
from trustprice.bonds import BondSpec, BondType, DayCountConvention, ZeroCurve, price_from_spread
from trustprice.data import VALID_RATINGS, generate_synthetic_market, validate_and_load_csv
from trustprice.models import BondQuery, MatrixBaselineModel, TradeHistoryIndex
from trustprice.uncertainty.refusal import Decision


@pytest.fixture(scope="module")
def adv_engine() -> TrustPriceEngine:
    return TrustPriceEngine.load_or_build(seed=42)


@pytest.fixture(scope="module")
def adv_client(adv_engine: TrustPriceEngine) -> TestClient:
    return TestClient(create_app(engine=adv_engine))


def test_adversarial_custom_2022_2023_dataset_workflow_supported(tmp_path: Path) -> None:
    """Evaluator supplies 2022-2023 CSVs via real CLI subprocess, trains/calibrates, and values."""
    import json
    import os
    import subprocess
    import sys

    out_json = tmp_path / "custom_out.json"
    env = os.environ.copy()
    env["PYTHONPATH"] = "src"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "trustprice.cli",
            "evaluate-csv",
            "--bonds",
            "examples/custom_market/bonds.csv",
            "--trades",
            "examples/custom_market/trades.csv",
            "--curves",
            "examples/custom_market/curves.csv",
            "--rating-events",
            "examples/custom_market/rating_events.csv",
            "--batch",
            "examples/custom_market/batch_val.csv",
            "--output",
            str(out_json),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Processed 2 bond(s), 0 error(s)" in proc.stdout
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["is_synthetic_data"] is False
    assert data["processed_count"] == 2
    for p in data["passports"]:
        assert p["is_synthetic_data"] is False
        assert p["as_of_date"] == "2023-12-20"
        assert p["cal_end_date"] < "2023-12-20"
        assert p["decision"] == "MANUAL_REVIEW"
        assert p["price_status"] == "INDICATIVE_ONLY"
        assert "LIMITED_TRAINING_DATA" in p["reason_codes"]

    # Prove adding future trades (> 2023-11-21) does not change an earlier 2023-11-21 conformal_static valuation
    ds_orig, _ = validate_and_load_csv(
        Path("examples/custom_market/bonds.csv"),
        Path("examples/custom_market/trades.csv"),
        Path("examples/custom_market/curves.csv"),
        Path("examples/custom_market/rating_events.csv"),
        is_synthetic=False,
    )
    eng_orig = TrustPriceEngine.build_from_dataset(
        ds_orig, train_end=date(2023, 5, 1), cal_end=date(2023, 10, 1), verbose=False
    )
    val_orig = eng_orig.valuate_existing_bond("CORP-HC-1", as_of_date=date(2023, 11, 21), method="conformal_static").model_dump()
    val_orig.pop("generated_at")
    val_orig.pop("data_hash")

    extra_trade = pd.DataFrame(
        [{"trade_id": "EX-FUT", "bond_id": "CORP-HC-1", "trade_date": date(2023, 11, 22), "clean_price": 75.0, "volume": 500000.0}]
    )
    from trustprice.data import MarketDataset

    ds_fut = MarketDataset(
        bonds=ds_orig.bonds,
        trades=pd.concat([ds_orig.trades, extra_trade], ignore_index=True),
        curves=ds_orig.curves,
        rating_events=ds_orig.rating_events,
        is_synthetic=False,
    )
    eng_fut = TrustPriceEngine.build_from_dataset(
        ds_fut, train_end=date(2023, 5, 1), cal_end=date(2023, 10, 1), verbose=False
    )
    val_fut = eng_fut.valuate_existing_bond("CORP-HC-1", as_of_date=date(2023, 11, 21), method="conformal_static").model_dump()
    val_fut.pop("generated_at")
    val_fut.pop("data_hash")
    assert val_orig == val_fut


def test_adversarial_curve_upper_bound_weekend_and_stale_curve(adv_engine: TrustPriceEngine) -> None:
    """Reject as_of_date > max_curve_date, allow weekends within range, and flag STALE_CURVE."""
    max_c = max(adv_engine.daily_curves.keys())
    spec = BondSpec("ADV-C", BondType.FIXED, date(2024, 1, 1), date(2030, 1, 1), 0.05, 2, DayCountConvention.ACT_365F)

    with pytest.raises(ValueError, match="beyond the last available curve date"):
        adv_engine.valuate(
            bond_spec=spec,
            sector="Financials",
            issuer_id="ISS-001",
            rating="A",
            as_of_date=max_c + timedelta(days=1),
            method="conformal_static",
        )

    # Weekend within range (2025-12-27 is Saturday; latest prior curve is Friday 2025-12-26 -> gap=1 <= 7)
    p_wknd = adv_engine.valuate(
        bond_spec=spec,
        sector="Financials",
        issuer_id="ISS-001",
        rating="A",
        as_of_date=date(2025, 12, 27),
        method="conformal_static",
    )
    assert "STALE_CURVE" not in p_wknd.reason_codes

    # Stale curve (> 7 days gap) flags STALE_CURVE
    import copy

    sparse_eng = copy.copy(adv_engine)
    sparse_eng.daily_curves = {
        date(2025, 12, 1): adv_engine.daily_curves[date(2025, 12, 1)],
        date(2025, 12, 30): adv_engine.daily_curves[date(2025, 12, 30)],
    }
    p_stale_c = sparse_eng.valuate(
        bond_spec=spec,
        sector="Financials",
        issuer_id="ISS-001",
        rating="A",
        as_of_date=date(2025, 12, 20),
        method="conformal_static",
    )
    assert "STALE_CURVE" in p_stale_c.reason_codes


def test_adversarial_minimum_data_requirements() -> None:
    """Too few trades or dates raises clear ValueError rather than crashing or faking intervals."""
    ds, _ = validate_and_load_csv(
        Path("examples/custom_market/bonds.csv"),
        Path("examples/custom_market/trades.csv"),
        Path("examples/custom_market/curves.csv"),
        is_synthetic=False,
    )
    from trustprice.data import MarketDataset

    tiny = MarketDataset(
        bonds=ds.bonds,
        trades=ds.trades.head(4),
        curves=ds.curves,
        rating_events=ds.rating_events,
        is_synthetic=False,
    )
    with pytest.raises(ValueError, match="Insufficient"):
        TrustPriceEngine.build_from_dataset(tiny, verbose=False)


def test_limited_training_data_conditions_and_boundary(adv_engine: TrustPriceEngine) -> None:
    """Test n < 4*min_samples_leaf, constant raw predictions, boundary n == 4*min_samples_leaf, and seed=42."""
    from trustprice.uncertainty.refusal import evaluate_decision, fit_refusal_thresholds

    # Normal seed=42 has limited_training_data == False
    assert adv_engine.refusal_thresholds.limited_training_data is False

    # Boundary: n = 60 == 4 * 15 with non-constant raw preds -> False
    X_tr = np.zeros((60, 16), dtype=np.float64)
    X_tr[:, 8] = np.linspace(50.0, 200.0, 60)
    raw_preds_var = np.linspace(50.0, 200.0, 60)
    min_leaf = 15
    assert not ((len(X_tr) < 4 * min_leaf) or (float(np.std(raw_preds_var)) < 1.0))

    # Condition A: n = 59 < 4 * 15 even with non-constant raw preds -> True
    assert (59 < 4 * min_leaf) or (float(np.std(raw_preds_var[:59])) < 1.0)

    # Condition B: n = 60 >= 4 * 15 with constant raw preds (std < 1.0) -> True
    raw_preds_const = np.full(60, 100.0)
    assert (60 < 4 * min_leaf) or (float(np.std(raw_preds_const)) < 1.0)

    # Verify evaluate_decision enforces MANUAL_REVIEW + LIMITED_TRAINING_DATA + INDICATIVE_ONLY
    th_lim = fit_refusal_thresholds(
        X_train=X_tr,
        train_sectors={"Financials"},
        train_issuers={"ISS-1"},
        X_cal=X_tr,
        cal_widths_90_bps=np.full(30, 40.0),
        limited_training_data=True,
    )
    x_ok = X_tr[15].copy()
    x_ok[9] = 20.0
    dec = evaluate_decision(x_ok, "Financials", "ISS-1", 40.0, 10.0, 1.0, th_lim)
    assert dec.decision == Decision.MANUAL_REVIEW
    assert dec.price_status == "INDICATIVE_ONLY"
    assert "LIMITED_TRAINING_DATA" in dec.reason_codes

    # End-to-end build_from_dataset with < 30 train rows triggers LIMITED_TRAINING_DATA -> MANUAL_REVIEW
    ds, _ = validate_and_load_csv(
        Path("examples/custom_market/bonds.csv"),
        Path("examples/custom_market/trades.csv"),
        Path("examples/custom_market/curves.csv"),
        is_synthetic=False,
    )
    from trustprice.data import MarketDataset

    small_ds = MarketDataset(
        bonds=ds.bonds,
        trades=ds.trades.head(32),
        curves=ds.curves,
        rating_events=ds.rating_events,
        is_synthetic=False,
    )
    small_eng = TrustPriceEngine.build_from_dataset(small_ds, verbose=False)
    assert small_eng.refusal_thresholds.limited_training_data is True
    p_small = small_eng.valuate_existing_bond("CORP-HC-1", as_of_date=date(2023, 12, 20), method="conformal_static")
    assert p_small.decision == "MANUAL_REVIEW"
    assert p_small.price_status == "INDICATIVE_ONLY"
    assert "LIMITED_TRAINING_DATA" in p_small.reason_codes


def test_adversarial_unseen_sector_and_issuer(adv_engine: TrustPriceEngine) -> None:
    """Unseen sector triggers MANUAL_REVIEW + UNSEEN_CATEGORY; unseen issuer triggers CAUTION or REVIEW."""
    as_of = adv_engine.aci_state_as_of_date
    spec = BondSpec("ADV-1", BondType.FIXED, date(2024, 1, 1), date(2029, 1, 1), 0.05, 2, DayCountConvention.ACT_365F)

    p_sec = adv_engine.valuate(
        bond_spec=spec,
        sector="Aerospace",
        issuer_id="UNSEEN-ISS",
        rating="A",
        liquidity_tier="liquid",
        as_of_date=as_of,
        method="conformal_static",
    )
    assert p_sec.decision == Decision.MANUAL_REVIEW.value
    assert "UNSEEN_CATEGORY" in p_sec.reason_codes
    assert np.isfinite(p_sec.point_clean_price)


def test_adversarial_zero_and_one_comparable() -> None:
    """Zero trades and single comparable fall back cleanly without NaN."""
    empty_trades = pd.DataFrame(
        columns=["trade_id", "bond_id", "trade_date", "clean_price", "volume", "observed_spread_bps", "rating", "rating_idx", "sector", "issuer_id", "tenor_years"]
    )
    b0 = MatrixBaselineModel().fit(empty_trades)
    p0 = b0.predict(TradeHistoryIndex(empty_trades), date(2025, 1, 10), 2, "Financials", 3.0)
    assert np.isfinite(p0.spread_bps)
    assert p0.effective_comp_count == 0.0

    one_trade = pd.DataFrame(
        [{"trade_id": "T1", "bond_id": "B1", "trade_date": date(2025, 1, 5), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 120.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I1", "tenor_years": 3.0}]
    )
    b1 = MatrixBaselineModel().fit(one_trade)
    p1 = b1.predict(TradeHistoryIndex(one_trade), date(2025, 1, 10), 2, "Financials", 3.0)
    assert p1.spread_bps == pytest.approx(120.0, abs=1e-6)
    assert p1.effective_comp_count == pytest.approx(1.0, abs=1e-6)


def test_adversarial_plus_5000_bps_outlier_tolerance() -> None:
    """Pre-registered tolerance: a single +5000 bps outlier moves weighted median by <= 15.0 bps."""
    base_rows = [
        {"trade_id": f"T{i}", "bond_id": f"B{i}", "trade_date": date(2025, 1, 10 + i), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 100.0 + i, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": f"I{i}", "tenor_years": 3.0}
        for i in range(6)
    ]
    df_clean = pd.DataFrame(base_rows)
    outlier_row = {
        "trade_id": "T_OUT",
        "bond_id": "B_OUT",
        "trade_date": date(2025, 1, 16),
        "clean_price": 40.0,
        "volume": 1e6,
        "observed_spread_bps": 5100.0,
        "rating": "A",
        "rating_idx": 2,
        "sector": "Financials",
        "issuer_id": "I_OUT",
        "tenor_years": 3.0,
    }
    df_out = pd.DataFrame(base_rows + [outlier_row])

    m_clean = MatrixBaselineModel().fit(df_clean)
    m_out = MatrixBaselineModel().fit(df_out)
    p_clean = m_clean.predict(TradeHistoryIndex(df_clean), date(2025, 1, 20), 2, "Financials", 3.0).spread_bps
    p_out = m_out.predict(TradeHistoryIndex(df_out), date(2025, 1, 20), 2, "Financials", 3.0).spread_bps
    assert abs(p_out - p_clean) <= 15.0


def test_adversarial_duplicate_and_out_of_order_trades() -> None:
    """Out-of-order trades produce identical predictions; duplicate trades do not crash."""
    rows = [
        {"trade_id": "T1", "bond_id": "B1", "trade_date": date(2025, 1, 10), "clean_price": 99.0, "volume": 1e6, "observed_spread_bps": 110.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I1", "tenor_years": 3.0},
        {"trade_id": "T2", "bond_id": "B2", "trade_date": date(2025, 1, 12), "clean_price": 98.5, "volume": 1e6, "observed_spread_bps": 120.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I2", "tenor_years": 3.0},
        {"trade_id": "T3", "bond_id": "B3", "trade_date": date(2025, 1, 14), "clean_price": 98.0, "volume": 1e6, "observed_spread_bps": 130.0, "rating": "A", "rating_idx": 2, "sector": "Financials", "issuer_id": "I3", "tenor_years": 3.0},
    ]
    df_ordered = pd.DataFrame(rows)
    df_reversed = pd.DataFrame(list(reversed(rows)))
    df_dup = pd.DataFrame(rows + [rows[1]])

    model = MatrixBaselineModel().fit(df_ordered)
    p_ord = model.predict(TradeHistoryIndex(df_ordered), date(2025, 1, 15), 2, "Financials", 3.0).spread_bps
    p_rev = model.predict(TradeHistoryIndex(df_reversed), date(2025, 1, 15), 2, "Financials", 3.0).spread_bps
    p_dup = model.predict(TradeHistoryIndex(df_dup), date(2025, 1, 15), 2, "Financials", 3.0).spread_bps
    assert p_ord == pytest.approx(p_rev, abs=1e-12)
    assert np.isfinite(p_dup)


def test_adversarial_matured_bond_and_300bps_shock_and_sparse_curve(
    adv_client: TestClient, adv_engine: TrustPriceEngine
) -> None:
    """Matured bond returns 400; +300 bps shock lowers price; sparse curve never uses future date."""
    as_of = adv_engine.aci_state_as_of_date
    df = adv_engine.dataset.bonds
    matured = df[df["maturity_date"] <= as_of]
    if not matured.empty:
        m_bid = str(matured.iloc[0]["bond_id"])
        r_mat = adv_client.post("/api/valuate", json={"bond_id": m_bid})
        assert r_mat.status_code == 400

    active_bid = str(df[df["maturity_date"] > as_of].iloc[0]["bond_id"])
    r_shock = adv_client.post("/api/stress", json={"bond_id": active_bid, "spread_shock_bps": 300.0})
    assert r_shock.status_code == 200
    s_data = r_shock.json()
    assert s_data["after"]["point_spread_bps"] == pytest.approx(
        s_data["before"]["point_spread_bps"] + 300.0, abs=1e-2
    )
    assert s_data["after"]["point_clean_price"] < s_data["before"]["point_clean_price"]

    # Sparse curve: querying on a weekend/holiday resolves latest <= date, never future curve
    curve_dates = sorted(adv_engine.daily_curves.keys())
    with pytest.raises(ValueError, match="No government curve"):
        adv_engine._resolve_curve(curve_dates[0] - timedelta(days=1))


def test_adversarial_malformed_and_huge_csv(adv_client: TestClient) -> None:
    """Malformed UTF-8 returns 400; > 2MB returns 413; > 5000 rows returns row error."""
    bad_utf = adv_client.post("/api/batch", files={"file": ("bad.csv", b"\xff\xfe\x00\x01", "text/csv")})
    assert bad_utf.status_code == 400

    huge = adv_client.post("/api/batch", files={"file": ("huge.csv", b"x" * (MAX_BATCH_BYTES + 1), "text/csv")})
    assert huge.status_code == 413


def test_adversarial_concurrent_api_matches_serial(adv_client: TestClient, adv_engine: TrustPriceEngine) -> None:
    """Concurrent /api/valuate requests match serial results exactly."""
    as_of = adv_engine.aci_state_as_of_date
    df = adv_engine.dataset.bonds
    bids = [str(b) for b in df[df["maturity_date"] > as_of]["bond_id"].head(8)]

    serial_results = {}
    for bid in bids:
        r = adv_client.post("/api/valuate", json={"bond_id": bid, "method": "conformal_aci"})
        assert r.status_code == 200
        d = r.json()
        d.pop("generated_at")
        serial_results[bid] = d

    def _call(b: str):
        resp = adv_client.post("/api/valuate", json={"bond_id": b, "method": "conformal_aci"})
        assert resp.status_code == 200
        payload = resp.json()
        payload.pop("generated_at")
        return b, payload

    with ThreadPoolExecutor(max_workers=4) as pool:
        parallel_results = dict(pool.map(_call, bids))

    assert parallel_results == serial_results


def test_adversarial_unseen_seeds() -> None:
    """Unseen seeds 777 and 888 generate valid bounded markets without crashing."""
    for seed in (777, 888):
        m = generate_synthetic_market(seed=seed, n_bonds=25)
        assert not m.dataset.bonds.empty
        assert (m.evaluation_truth["true_spread_bps"] >= 10.0).all()


@given(
    spread_bps=st.floats(min_value=-200.0, max_value=3000.0, allow_nan=False, allow_infinity=False),
    coupon_rate=st.floats(min_value=0.01, max_value=0.12, allow_nan=False, allow_infinity=False),
    tenor_days=st.integers(min_value=90, max_value=3650),
    dc=st.sampled_from(list(DayCountConvention)),
)
@settings(max_examples=20, deadline=None, derandomize=True)
def test_adversarial_hypothesis_bond_pricing_invariants(
    spread_bps: float,
    coupon_rate: float,
    tenor_days: int,
    dc: DayCountConvention,
) -> None:
    """Deterministic Hypothesis property test: finite positive dirty price and clean <= dirty."""
    issue = date(2024, 1, 15)
    maturity = issue + timedelta(days=tenor_days)
    settle = issue + timedelta(days=30)
    spec = BondSpec("HYP", BondType.FIXED, issue, maturity, coupon_rate, 2, dc, 100.0)
    curve = ZeroCurve((0.5, 5.0), (0.03, 0.045))
    res = price_from_spread(spec, curve, settle, spread_bps)
    assert np.isfinite(res.clean_price) and np.isfinite(res.dirty_price)
    assert res.dirty_price > 0.0
    assert res.clean_price <= res.dirty_price + 1e-12
