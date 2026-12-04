# Design Decisions

## Step 1: Stack, Pinned Dependencies, and Build Pipeline

- **Python 3.11 + FastAPI + scikit-learn**: FastAPI provides typed request/response validation and static asset serving on a single port (`8000`), while NumPy, pandas, SciPy, and scikit-learn cover deterministic bond math and tabular spread modelling without external runtime network calls.
- **Exact Pinned Lockfiles (`requirements.lock` and `package-lock.json`)**: All direct Python dependencies are pinned in `requirements.in` and compiled with `uv pip compile --universal --python-version 3.11 --generate-hashes` into `requirements.lock` so `pip install --require-hashes` works identically on both Windows (local Python 3.11 conda env) and Linux (Docker).
- **Multi-stage Docker Build with Digest-Pinned Base Images**: `node:22-slim` builds the React/Vite UI into static assets, and `python:3.11-slim` runs only the Python runtime and built assets. Both base images are pinned by their exact SHA-256 manifest digests from Docker Hub.
- **Container Entrypoint Fails Fast on Evaluation Error**: The container runs `python -m trustprice.eval_sample` before starting `uvicorn`, so any failure in the sample evaluation exits non-zero immediately.
- **GitHub Actions CI**: Because Docker is not installed on the local development machine, GitHub Actions (`ubuntu-24.04` runner, actions pinned by commit SHA) runs `make test` and times an uncached `make run` (failing if it exceeds 180 seconds).

## Step 2: Bond Mathematics

- **Continuous Compounding & ACT/365F Discounting**: All present-value discounting uses continuous compounding `exp(-(r(t) + s) * t)` where `t = (pay_date - settlement_date).days / 365.0` (ACT/365F), regardless of the bond's accrual day count.
- **Accrual Conventions**:
  - `ACT/365F`: actual days divided by `365.0`.
  - `30/360`: ISDA Bond Basis rules with no February adjustment.
  - `ACT/ACT_ISDA`: calendar-year day split (`366` in leap years, `365` in non-leap years), which differs from `ACT/ACT ICMA` (coupon-period-based).
- **Schedule Generation & Stubs**: Coupon dates are generated backward from `maturity_date` using the maturity day anchor so month-end dates do not drift across 30/28/29-day months. If `issue_date` does not align with a backward step, the first period forms a short first stub. Holiday/business-day adjustment is not modelled.
- **Zero Curve Interpolation**: Piecewise-linear interpolation inside the curve domain and flat extrapolation outside `[min_tenor, max_tenor]`.
- **Spread Solver Bracket**: Brent's method (`scipy.optimize.brentq`) searches `[-1000.0, 20000.0]` bps (`-10%` to `+200%` spread) to accommodate both negative-rate/tight regimes and distressed credit spreads.

## Step 3: Synthetic Market & Data Contract

- **Day Index & Business Days**: Business days (`pd.bdate_range`) from `2024-01-01` to `2025-12-30` (730 calendar days) are used for curves, trades, and daily evaluation truth. Day index maps as `day_idx = (as_of_date - date(2024, 1, 1)).days`.
- **Time-Ordered Splits**:
  - `train`: `day_idx < 420` (`< 2025-02-24`)
  - `calibration`: `420 <= day_idx < 560` (`2025-02-24` to `2025-07-13`)
  - `test`: `day_idx >= 560` (`>= 2025-07-14`)
  - Stress window: `600 <= day_idx <= 660`, sitting strictly inside `test` with normal test days before and after.
- **Hidden True Spread Formula**:
  - `true_spread_bps = max(10.0, base(r) + sector_adj + tenor_term + issuer_effect + liq_base + market_widening + liq_interaction)`
  - `base(r) = 35 + 22*r + 6.5*r^2` for `r in {0..5}` (`AAA..B`)
  - `tenor_term = 14.0 * ln(1 + tau) + 1.8 * r * sqrt(tau)` where `tau = (maturity_date - as_of_date).days / 365.0` (rating interaction explicitly uses `sqrt(tau)`)
  - Market factor `M_t = mu_t + 0.94 * (M_{t-1} - mu_{t-1}) + eps_t` with `mu_t = 0.0` normally (`sigma_eps = 0.28`) and `mu_t = 1.8` in stress (`sigma_eps = 0.55`).
  - `m_pos = max(M_t, 0.0)` applies both inside and outside stress (`market_widening = (18 + 6*r) * m_pos`, `liq_interaction = 0.35 * m_pos * liq_base`).
- **Separate RNG Streams & Cold-Start**: Six independent `SeedSequence` streams isolate bonds, ratings, curves, market factor, trades, and noise so enabling `stress_regime=True` never alters the bond universe or ratings. ~15% of issuers are held out from `train` trades to test cold-start valuation, and ~10% of bonds never trade.
- **Calibration Bucket Pooling Fallback**: If any `(split='calibration', liquidity_tier)` bucket has fewer than 30 trades, conformal calibration falls back to pooling adjacent buckets or the global calibration residual distribution.
- **Cold-Start Issuers in Calibration**: In the default seeded synthetic market (`seed=42, n_bonds=120`), cold-start issuers have `0` trades in `train` (to test cold-start valuation), `233` trades in `calibration`, and `223` trades in `test`.

## Step 4: Spread Models

- **Target & Zero Leakage**: Observed trade spreads are solved from `trades.clean_price` using `spread_from_price` without ever reading `evaluation_truth`. Evaluation is walk-forward: models stay frozen after fitting on `train`, while point-in-time features on date `d` may use earlier observed trades (`trade_date < d`).
- **Rating-Adjusted Matrix Baseline**: Learns a train-only non-decreasing rating ladder `rating_prior_bps[0..5]`, adjusts each comparable trade's spread by `(rating_prior[target] - rating_prior[comp])`, weights comparables by rating distance, sector match, tenor distance, and recency decay, and aggregates with a **weighted median** so isolated outlier prints do not skew the quote. When no prior comparables exist, it falls back to `rating_prior_bps`.
- **ML Model & Train-Only Tuning**: `HistGradientBoostingRegressor(loss="absolute_error", early_stopping=False, random_state=seed)` is tuned on a 75/25 chronological **date split** inside `train` (zero date overlap) over a small fixed grid, then refit on full `train`.
- **Own-Bond History & Missing History**: Own-bond features are `has_own_history` (0/1), `own_last_spread_bps` (set to `baseline_spread_bps` when missing), `own_spread_diff_bps` (`0.0` when missing), and `days_since_last_bond_trade` (capped at `365.0` when missing). Because every bond's first trade in `train` has `has_own_history = 0`, the model learns the no-history case directly from `train`.
- **Guaranteed Rating Monotonicity**: Both Baseline and ML rebuild rating-dependent features across all 6 ratings `AAA..B` and apply `IsotonicRegression(increasing=True)` identically in tuning, evaluation, and inference.
- **Observed ML Losses & Stress Bias (Step 4)**:
  - On unseen seeds without retuning, ML lost to Baseline on MAE in `seed=101` (`observed/cold_start`: `22.93 > 22.81` bps) and `seed=202` (`observed/stress`: `29.54 > 27.82` bps; `truth/never_traded`: `39.43 > 36.32` bps), and had slightly higher RMSE in `semi_liquid` on `seed=42` (`72.84 vs 69.91` observed; `63.53 vs 63.47` truth) because L1 loss optimizes MAE rather than squared error.
  - Both models exhibit large negative bias during the stress window (`-85.59` bps ML truth bias and `-95.91` bps Baseline truth bias on `seed=42` stress days).
  - **Suspected cause (untested)**: Models remain frozen after `train` (which contains no stress regime), while the 20-day rolling `market_recent_median_spread` and recency-weighted comparables lag a sudden level shift and are dominated by tighter liquid trades, causing systematic under-prediction when spreads widen abruptly.

## Step 5: Uncertainty Calibration

- **Out-of-Fold $\sigma(x)$ & Staleness Factor**: `SigmaEstimator` fits `HistGradientBoostingRegressor(loss="absolute_error", early_stopping=False)` on **time-ordered out-of-fold residuals** inside `train` (4 expanding chronological folds) so $\sigma(x)$ never underestimates error from in-sample overfitting. `days_since_last_bond_trade` is excluded from $\sigma(x)$'s features and enters solely through the non-decreasing staleness multiplier $1 + c \cdot \ln(1 + \max(0, d))$, where $c \ge 0$ is estimated on the same out-of-fold train residuals.
- **Finite-Sample Quantile & Tier Pooling**: `SplitConformalCalibrator` calibrates on `calibration` data only by `liquidity_tier` using rank $k = \lceil (n+1)(1-\alpha) \rceil$. If $k > n$, it pools hierarchically (`semi_liquid + illiquid` → `global`); if still $k > n$, it returns an unbounded interval flagged `INSUFFICIENT_CALIBRATION` and never passes infinite spreads to the bond pricer.
- **ACI & Clipping Limits**: Adaptive Conformal Inference (Gibbs & Candès, 2021) uses fixed step $\gamma = 0.02$ and clips $\alpha_t \in [0.005, 0.50]$ (set prior to looking at `test`). Clipping $\alpha_t$ at `0.005` prevents intervals from exploding indefinitely during prolonged stress, which also caps how far ACI can widen if empirical miscoverage persists. All date-$t$ intervals are issued before any date-$t$ observed trade outcomes update $\alpha_{t+1}$ for dates $> t$. Nesting (`80% ⊆ 90% ⊆ 95%`) is enforced explicitly on quantiles before evaluation and inference.
- **Observed vs. Hidden-Truth Coverage**: Observed test trades include microstructure noise ($\sigma \in \{4, 12, 28\}$ bps, $1.8\times$ in stress) plus 2.5% outlier prints, whereas `evaluation_truth` is the noiseless underlying spread. Because conformal scores are calibrated on noisy observed trades, static intervals typically achieve slightly higher coverage on noiseless truth during normal periods.
- **When the Coverage Guarantee Does Not Hold**: Finite-sample split conformal guarantees $\ge 1 - \alpha$ marginal coverage only under **exchangeability** between calibration and test samples. Under market regime shifts (the day `600–660` stress window, non-stationarity, or unrepresented credit shocks), exchangeability fails and static conformal fails under stress (`44.28%` observed / `40.45%` truth coverage at 90% on `seed=42`). ACI adapts over time from observed outcomes, but on the 4 seeds shown (`42, 101, 202, 303`) ACI still under-covers observed trades overall (`0.7640/0.8513/0.9114` on `seed=42`, `0.7974/0.8958/0.9440` on `101`, `0.7713/0.8704/0.9327` on `202`, `0.7916/0.8908/0.9428` on `303`), produces much wider intervals (`221.18` bps vs `77.61` static / `77.49` quantile at 90% on `seed=42`), and does not beat the uncalibrated quantile model on overall observed Winkler score for `seed=42` (`232.53` vs `202.65` at 80%, `296.52` vs `281.47` at 90%, `374.44` vs `365.74` at 95%).

## Step 6: Refusal Policy, Valuation Passport & API

- **Calibration-Only Thresholds & Explicit Decision Combination**: `RefusalThresholds` are derived strictly from `train` OOD feature statistics and `calibration` percentiles (`effective_comp_count`, `ood_distance`, `days_since_last_bond_trade` for `STALE_TRADE_HISTORY`, and 90% conformal width). Any review condition produces `MANUAL_REVIEW` (`price_status="INDICATIVE_ONLY"`), otherwise any caution condition produces `QUOTE_WITH_CAUTION`, otherwise `QUOTE`. Unbounded intervals (`INSUFFICIENT_CALIBRATION`) always return `null` bounds, `UNBOUNDED_INTERVAL`, and `MANUAL_REVIEW`.
- **Single-Fit Startup Artifact & Frozen ACI State**: `eval_sample` trains and calibrates once on `seed=42` (`n_bonds=120`) and saves a version-hashed artifact (`code_version_hash` over `src/trustprice/**/*.py`, plus `seed` and `n_bonds`); the FastAPI lifespan loads it without retraining. `conformal_aci` serves only `aci_state_as_of_date` (`2025-12-30`), and `conformal_static` blocks any `as_of_date < 2025-07-14` (`DEFAULT_CAL_END_DATE`) so no valuation uses future training or calibration data.
- **Upload & Output Safety**: `/api/batch` enforces the 2 MB size limit while streaming chunks and caps rows at 5,000; CSV CLI output escapes formula prefixes (`=`, `+`, `-`, `@`, tab, CR), and all JSON responses are checked for finite numbers.
- **Refusal Behaviour & Limits**: Across seeds `42, 101, 202, 303`, refusal reduces accepted MAE vs. random refusal by **`+1.78` to `+17.67` bps (`10.1%` to `51.0%`)** overall (`+0.83` to `+2.61` bps / `6.1%` to `16.0%` before stress, `+2.25` to `+23.07` bps / `7.9%` to `38.5%` during stress, `+1.23` to `+6.82` bps / `8.1%` to `28.3%` after stress). On `seed=42`, the refusal rate is `55.7%` overall and `90.7%` in stress, and accepted stress cases (`n=56`) have only `58.9%` coverage at 90% nominal: refusal lowers error but does not guarantee coverage.
- **Artifact Trust Boundary**: The startup pickle artifact is created only by our own container (`eval_sample.py` / `TrustPriceEngine.load_or_build`) and is never loaded from user input; missing, corrupt, or mismatched (`seed`, `n_bonds`, `code_version_hash`) artifacts trigger a safe rebuild.
- **ACI Sensitivity & Upward Nesting Limitation**: Under per-trade ACI updates (`gamma = 0.02`), a single day's burst of noisy/outlier trades can swing `alpha_t` sharply: after the final day's (`2025-12-30`) 17 trade outcomes, `alpha_80` and `alpha_90` hit the `0.005` floor, and upward nesting (`q(80) <= q(90) <= q(95)`) lets `alpha_80 = 0.005` widen the 90% and 95% intervals enough to push all 107 active bonds into `MANUAL_REVIEW`. Freezing the API's `2025-12-30` ACI state strictly before `2025-12-30`'s own outcomes eliminates same-day look-ahead, while leaving this structural sensitivity as a known limitation. *Possible fixes (untested future work)*: daily-batch ACI updates using mean daily miscoverage, separate per-level `gamma` scaling, or capping downward nesting propagation.

## Step 8: Custom-CSV Workflow & Adversarial Hardening

- **Custom-CSV Splits & Minimum Data Requirements**: `TrustPriceEngine.build_from_dataset()` derives `train` / `calibration` / `test` boundaries from the dataset's own sorted unique trade dates (55% / 20% / 25% by date when not explicitly supplied), requiring at least 12 solved trades, 6 unique trade dates, 10 training trades, and 1 calibration trade. These minimums only allow the code to run and **do not imply reliable estimates** (small training sets may yield a near-constant ML model). Exact finite-sample conformal quantiles require at least **`4`**, **`9`**, and **`19`** calibration trades for **80%**, **90%**, and **95%** coverage respectively; below those counts, `SplitConformalCalibrator` returns `null` bounds with `INSUFFICIENT_CALIBRATION` and `MANUAL_REVIEW`. Missing ratings in `train` are interpolated along the monotonic rating ladder, and observable liquidity tiers are inferred from `train` trade counts (`>=15` liquid, `>=4` semi_liquid, else illiquid).
- **Limited Training Data Guard (`LIMITED_TRAINING_DATA`)**: Evaluated strictly on `train` data and model settings (never test): if `len(train_df) < 4 * min_samples_leaf` (requiring enough rows for more than one split in principle, i.e., `>= 60` rows when `min_samples_leaf=15`) or `std(raw_train_preds) < 1.0` bps (fixed engineering threshold, not a tuned value, measured on raw model predictions before ladder projection), `RefusalThresholds.limited_training_data` is `True` and every valuation is forced to `MANUAL_REVIEW` (`INDICATIVE_ONLY`) with `LIMITED_TRAINING_DATA`. This `4 * min_samples_leaf` rule was adopted after inspecting the 36-trade illustrative example (`examples/custom_market/`), where all 4 tuning configs tied with zero splits on the ~27-row tuning fit split (making tuning uninformative) and the final 36-row fit had only 1 split per tree (`2` leaves, placing both `CORP-HC-1` and `CORP-TEL-3` in the same `92.6521` bps leaf). This rule only makes the system refuse more, and passing it still does not prove reliability. *Point-estimator trade-off*: we keep the ML estimator rather than swapping to the comparables baseline at inference time because swapping point estimators would require recalibrating `SigmaEstimator` and `SplitConformalCalibrator` on baseline residuals; `MANUAL_REVIEW` already prevents auto-quoting.
- **Curve Bounds & `STALE_CURVE`**: Requests with `as_of_date > max(curve_date)` are rejected; dates within `[min_curve_date, max_curve_date]` resolve the latest curve `<= as_of_date` (allowing weekends/holidays) and flag `STALE_CURVE` if the gap exceeds `7` days.









