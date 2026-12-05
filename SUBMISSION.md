Submission Header: Problem 2: Illiquid Asset Valuation & Uncertainty Calibration

Candidate Name: Aryaman Garg

Institution & Roll Identifier: VIT Bhopal University | 23BCE10871

GitHub Repository Link: https://github.com/aryaman0406/yubi-challenge-trustprice

Target Commit Hash: 984eed7ded011b26f0f7c1733d522b063981b6dc

## 1. Problem Definition
Many corporate bonds rarely trade, so the last price may be old while curves and ratings keep moving. A useful tool must price them without peeking at the future, say how unsure it is, and decline to quote on weak evidence.

## 2. Solution Approach with Usecase
TrustPrice is built around one idea: a valuation engine should know when it doesn't know.
1. An analyst runs `make run` and opens `http://localhost:8000`, or values their own CSV files with `cli.py evaluate-csv`.
2. The engine finds a comparable-bond baseline, refines it with a machine learning model, adds calibrated ranges, and returns a Valuation Passport: `QUOTE`, `QUOTE_WITH_CAUTION` or `MANUAL_REVIEW`. With too little training data, prices are marked `INDICATIVE_ONLY`.
3. The analyst checks the ranges and comparables, or applies a shock such as `+300 bps`.

Caution has a cost: on unseen seeds it refused `25.46%–43.00%` of trades to lower error on the rest.

## 3. User Interface Design
The React interface loads no external assets and offers light and dark themes and a one-column phone layout. It values `BOND-0005` on first load to show a refusal immediately and offers example buttons. Five views: **Valuation Desk** (decision, price, nested 80/90/95% chart, comparables), **Passport** (JSON, hashes, reasons), **Stress Lab** (before and after; staleness override is opt-in), **Model Health** (coverage and refusal curves) and **CSV Upload** (row errors, formula-injection protection).

## 4. System Architecture & Technical Approach
- **Bond math:** `ACT/365F`, `30/360` and `ACT/ACT ISDA` schedules, curve interpolation, `dirty=sum(CF_i*exp(-(r(t_i)+s)*t_i))`, spread solving with `scipy.optimize.brentq`, duration and DV01.
- **Data structures:** sorted per-date trade arrays (`TradeHistoryIndex`) and dictionary lookups avoid repeated DataFrame scans.
- **Models:** a weighted-median comparable baseline with rating monotonicity (PAVA), then `HistGradientBoostingRegressor` (`early_stopping=False`), which suits small tabular data.
- **Uncertainty:** an out-of-fold error-scale model, score `|y-yhat|/(sigma*staleness)`, conformal rank `k=ceil((n+1)*(1-alpha))`, and adaptive conformal inference (ACI): `alpha_{t+1}=clip(alpha_t+gamma*(alpha-err_t),0.005,0.50)`.

## 5. Invariants, Concurrency & Edge Conditions
Tests check that:
1. Point spreads never improve as ratings worsen (`AAA<=...<=B`). This is not claimed for range bounds.
2. Only trades strictly before the valuation date are used.
3. Below `4/9/19` calibration trades (80/90/95%), bounds are `null` with `INSUFFICIENT_CALIBRATION`.
4. If `n_train<4*min_samples_leaf` or training predictions vary by `std<1.0 bps`, the result is `LIMITED_TRAINING_DATA` and `MANUAL_REVIEW`.
5. Concurrent API requests match serial results.
6. Edge cases: zero or one comparable, `+5000 bps` outliers, duplicates, matured bonds, stale curves, and malformed or oversized CSVs.

## 6. Empirical Benchmarks & Performance Metrics
Machine: `Windows-10-10.0.26300-SP0`, 12 cores, `15.70 GB` RAM, Python `3.11.18`, `numpy 2.4.6`, `pandas 3.1.2`, `scipy 1.17.1`, `scikit-learn 1.9.1`, `fastapi 0.165.0`, `pydantic 2.14.4`. Data is synthetic (120 bonds), five unseen seeds `1001–1005` (`docs/BENCHMARKS.md`), measured before the final interface and cleanup commits and not re-run.

|Metric|Mean|Min|Max|
|---|---:|---:|---:|
|Observed MAE, base/ML (bps)|25.16/20.32|22.24/18.45|27.65/22.62|
|Truth MAE, base/ML (bps)|30.76/23.48|26.72/20.96|34.63/26.73|
|ACI coverage 80/90/95 (%)|79.22/88.96/93.90|78.34/87.94/93.18|80.04/89.86/94.68|
|90% coverage, static/quantile (%)|82.27/79.65|75.36/73.03|87.36/85.14|
|90% Winkler, quantile/static/ACI|162.62/158.90/165.28|147.28/145.99/153.88|176.22/189.17/175.91|
|Refusal (%) / error gain (bps)|34.92/+5.15|25.46/+1.75|43.00/+8.83|

Latency (seed 42, 200 warm calls): in-process `p50/p95/p99 = 8.42/12.82/13.71 ms`; HTTP test client `13.21/17.80/18.97 ms`; 500-row batch `120.8 bonds/sec`. All 59 tests pass.

## 7. Trade-Off Analysis & Scalability Limits
- Training once at startup keeps requests fast but prevents live retraining.
- ACI comes closest to target coverage, yet falls slightly short, has the worst average 90% Winkler score, and guarantees nothing under regime shifts.
- Refusal can hurt: during stress on seed `1001` it refused `92.0%` and did `6.70 bps` worse than random. ML also lost to the baseline on seed `1004` semi-liquid truth (`22.58` vs `22.09 bps`).
- Scaling: with profiling on, `120` bonds took `152.75s` (`93.74s` without) and `240` took `448.27s`. Runs at `480` and `1200` hit the 30-minute cap. The bottleneck is comparable search (`O(N_queries x N_window)`). An unmeasured two-point extrapolation for `1200` bonds is `~5502s`. I would first test vectorising the weighted median.
- Demo data ends `2025-12-30`; later dates are rejected because no curve exists.

## 8. AI Assistance Audit Log (Mandatory)
I used **Google Antigravity** for implementation, testing and benchmarking, and **Claude Sonnet 5.5** for planning, prompts and review. Real AI flaws (`docs/AI_LOG.md`):
1. **Look-ahead in static conformal:** dates before `2025-07-14` could use future outcomes. Such dates are now rejected.
2. **Same-day leak in ACI:** same-day trades updated the state, pushing all 107 active bonds into `MANUAL_REVIEW`. Using only earlier days gave `25/26/56` quote/caution/review.
3. **Unverified explanation:** AI blamed constant predictions on `min_samples_leaf=20`; the actual value was `15`. This led to the `4*min_samples_leaf` rule.
4. **Misleading interface:** old prices stayed visible after a rejection, and Stress Lab silently overrode staleness. Manual testing exposed both.
