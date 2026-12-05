Submission Header: Problem 2: Illiquid Asset Valuation & Uncertainty Calibration
Candidate Name: [Full Name]
Institution & Roll Identifier: [College Name | Roll Number]
GitHub Repository Link: https://github.com/aryaman0406/yubi-challenge-trustprice
Target Commit Hash: [Exact 7-to-40 character SHA]

## 1. Problem Definition
Illiquid corporate bonds trade infrequently with sparse, noisy prints while curves and ratings evolve. A valuation tool must estimate fair spread and clean/dirty price without look-ahead bias, quantify finite-sample uncertainty, and refuse to auto-quote when comparable evidence is stale, sparse, or out-of-distribution.

## 2. Solution Approach with Usecase
1. **Launch**: Analyst runs `make run` (`http://localhost:8000`) or `cli.py evaluate-csv` on custom CSVs (`bonds`, `trades`, `curves`, `rating_events`, `batch`).
2. **Valuate**: Engine computes a comparable baseline, refines via monotonic ML, scales conformal intervals, and emits a Valuation Passport (`QUOTE`, `QUOTE_WITH_CAUTION`, or `MANUAL_REVIEW`; `INDICATIVE_ONLY` when training data is limited).
3. **Inspect**: Analyst reviews intervals, comparables, or `+300 bps` shocks.
Trade-offs: `MANUAL_REVIEW` refuses `25.46%–43.00%` of unseen-seed trades to lower accepted MAE; `conformal_aci` trades wider 90% intervals (`95.48–123.30 bps`) for adaptivity over static conformal.

## 3. User Interface Design
The local React + TypeScript + Vite + Recharts UI (`http://localhost:8000`, zero external assets, dark/light toggle) has five screens: **Valuation Desk** (80/90/95% bands, decision, comparables), **Passport** (JSON, hashes, reasons), **Stress Lab** (non-mutating shock comparison), **Model Health** (MAE, coverage, refusal curves), and **CSV Upload** (batch validation, formula-injection protection).

## 4. System Architecture & Technical Approach
- **Bond Math (`bonds/`)**: Schedules (`ACT/365F`, `30/360`, `ACT/ACT ISDA`), zero-curve interpolation, `dirty=sum(CF_i*exp(-(r(t_i)+s)*t_i))`, `scipy.optimize.brentq` spread inversion, duration, DV01.
- **Data Structures**: Sorted per-date `TradeHistoryIndex` arrays and dict curve/rating lookups avoid DataFrame scans during walk-forward queries.
- **ML (`models/`)**: Weighted-median comparable baseline + PAVA monotonicity, and `HistGradientBoostingRegressor` (`early_stopping=False`) for fast histogram-binned splits on tabular comparable features.
- **Uncertainty (`uncertainty/`)**: OOF `SigmaEstimator`, normalized score `|y-yhat|/(sigma*staleness)`, rank `k=ceil((n+1)*(1-alpha))`, and ACI update `alpha_{t+1}=clip(alpha_t+gamma*(alpha-err_t),0.005,0.50)`.

## 5. Invariants, Concurrency & Edge Conditions
Tests establish: (1) point-spread rating monotonicity (`AAA<=...<=B`, PAVA) for baseline and ML point estimates (not claimed for interval bounds); (2) strict `<as_of_date` filtering in `TradeHistoryIndex` and ACI updates; (3) `null` bounds + `INSUFFICIENT_CALIBRATION` below `4/9/19` calibration trades (80/90/95%); (4) `LIMITED_TRAINING_DATA` + `MANUAL_REVIEW` when `n_train<4*min_samples_leaf` or raw train `std<1.0 bps`; (5) concurrent `/api/valuate` requests match serial outputs (`test_adversarial_concurrent_api_matches_serial`); (6) edge cases: `0/1` comparable, `+5000 bps` outlier, duplicates, matured bonds, stale/missing curves, malformed/oversized CSVs, 2022–2023 CSVs.

## 6. Empirical Benchmarks & Performance Metrics
Env: `Windows-10-10.0.26300-SP0`, 12 cores, `15.70 GB` RAM, Python `3.11.18`, `numpy 2.4.6`, `pandas 3.1.2`, `scipy 1.17.1`, `scikit-learn 1.9.1`, `fastapi 0.165.0`, `pydantic 2.14.4`. Synthetic market (`n_bonds=120`, 6-stream seeded trades/curves/ratings, stress window), 5 unseen seeds (`1001–1005`, `1,598–2,189` obs trades/seed; `docs/BENCHMARKS.md`):

| Metric | Mean | Min | Max |
| --- | ---: | ---: | ---: |
| Obs Base/ML MAE (bps) | 25.16/20.32 | 22.24/18.45 | 27.65/22.62 |
| Truth Base/ML MAE (bps) | 30.76/23.48 | 26.72/20.96 | 34.63/26.73 |
| Obs ACI Cov 80/90/95% (%) | 79.22/88.96/93.90 | 78.34/87.94/93.18 | 80.04/89.86/94.68 |
| Obs Static/Quant 90% Cov (%) | 82.27/79.65 | 75.36/73.03 | 87.36/85.14 |
| Obs 90% Winkler (Q/S/ACI) | 162.62/158.90/165.28 | 147.28/145.99/153.88 | 176.22/189.17/175.91 |
| Refusal (%) / Err Red (bps) | 34.92/+5.15 | 25.46/+1.75 | 43.00/+8.83 |

Latency (`seed=42`, 200 calls post-warmup): in-process `p50=8.42/p95=12.82/p99=13.71 ms`; HTTP `TestClient` `p50=13.21/p95=17.80/p99=18.97 ms`; 500-row batch `120.8 bonds/sec`. All 58 pytest tests pass.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: training once into a startup artifact (`load_or_build`: fast requests, slower startup, no live retraining); recomputing comparables across the 6-rating ladder (point-spread rating consistency, higher build cost). ACI gets closest to nominal coverage but has the worst mean 90% Winkler score on fresh seeds (165.28 vs quantile 162.62, static 158.90). Limits: synthetic data; observed ACI coverage (`79.22%/88.96%/93.90%`) is slightly below nominal with no guarantee under regime shift (`alpha_t` oscillates under stress); `seed 1001` `during_stress` refusal (`92.0%`) scored `-6.70 bps` vs random; ML lost to baseline on `seed 1004` `truth/semi_liquid` (`22.58>22.09 bps`). Scaling (`seed=42`, `cProfile`+`tracemalloc`): `1x` (`n=120`) `152.75s` (`93.74s` uninstrumented), `2x` (`n=240`) `448.27s` (`3.01x` build); `4x` (`n=480`) and `10x` (`n=1200`) hit the 30-min cap (`INCOMPLETE`). Bottleneck: `baseline.predict_ladder` (`72.2%->83.3%` of build, `3.47x`, `O(N_queries x N_window)`). Two-point `10x` extrapolation (NOT measured): `~5502s` (`91.7m`) instrumented build. Untested remediation: hoist `_base_weights`, vectorize 6-rung weighted median, share `(N,6,F)` features.

## 8. AI Assistance Audit Log (Mandatory)
Tools: **Google Antigravity** (`[EXACT MODEL NAME(S) SHOWN IN ANTIGRAVITY]`) for implementation, testing, benchmarking; **Claude Sonnet 5.5** for planning, prompts, review. Flaws fixed (`docs/AI_LOG.md`):
1. **Static conformal look-ahead**: `valuate()` allowed `conformal_static` on `<DEFAULT_CAL_END_DATE` (`2025-07-14`), leaking future outcomes; fixed by rejecting `as_of_date<cal_end_date`.
2. **ACI same-day look-ahead**: `build_from_seed()` updated `aci_updater` on `2025-12-30` trades, making all 107 active bonds `MANUAL_REVIEW`; restricting updates to `d<aci_state_date` yielded `25 QUOTE`, `26 QUOTE_WITH_CAUTION`, `56 MANUAL_REVIEW`.
3. **Unverified leaf claim**: Diagnostics disproved the claim that `min_samples_leaf=20` caused constant output (`best_params` used `15`, allowing 1 split on 36 rows), leading to the `4*min_samples_leaf` rule.
