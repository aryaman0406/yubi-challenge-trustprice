# AI Assistance Audit Log

Real mistakes, flawed assumptions, or bugs caught during development are appended here with: **What**, **How found**, and **Fix**.

## Entry 1 — Stress Window Overlapping Calibration Period (Planning Flaw)
- **What**: The initial Prompt 3 plan placed the synthetic stress regime at calendar days `540–610` while the calibration split ran to day `560`, which would have leaked stress-regime observations into conformal calibration and left no clean pre-stress test baseline.
- **How found**: Caught during plan review before implementation of Step 3.
- **Fix**: Moved the stress window to calendar days `600–660` (`2025-08-23` to `2025-10-22`), placing it strictly inside the test period (`>= day 560`, `2025-07-14`) with normal test business days both before (`30` days) and after (`49` days) stress (`43` days).

## Entry 2 — Redundant Schedule & DataFrame Sorting in Synthetic Generator (Step 3)
- **What**: `generate_synthetic_market` originally called `accrued_interest` (regenerating cash-flow schedules) and `get_point_in_time_rating` (filtering/sorting a pandas DataFrame) inside the ~60,000-iteration daily `(bond, business_day)` loop, causing generation + tests to exceed 60 seconds.
- **How found**: Observed a >60s timeout when running `pytest` and timing `generate_synthetic_market(seed=42, n_bonds=120)`.
- **Fix**: Precomputed `CashFlow` lists and sorted per-bond rating timelines once per bond, bringing generation down to `0.689s`.

## Entry 3 — Repeated `IsotonicRegression` Instantiation & 18x Sorting in Matrix Baseline (Step 4)
- **What**: `project_monotonic_ladder` instantiated `sklearn.isotonic.IsotonicRegression` on 6-element arrays ~30,000 times per seed, and `MatrixBaselineModel.predict_ladder` called `np.argsort` 18 times per query across the 6-rating ladder, pushing 4-seed evaluation past 120 seconds.
- **How found**: Timed `evaluate_spread_models` on `seed=42` and inspected per-phase timings.
- **Fix**: Replaced `IsotonicRegression` on 6 floats with exact Pool Adjacent Violators (PAVA) and hoisted the target-rating-independent `np.argsort` once per query using shift invariance.

## Entry 4 — Historical `as_of_date` Look-Ahead in `conformal_static` API (Step 6)
- **What**: `TrustPriceEngine.valuate()` allowed `method="conformal_static"` for any `as_of_date >= issue_date`, including dates before `DEFAULT_CAL_END_DATE` (`2025-07-14`).
- **How found**: Caught during pre-Prompt-7 review of API date-guard logic.
- **Effect**: Requesting `conformal_static` on dates inside `train` or `calibration` (`< 2025-07-14`) would have evaluated the fitted model, conformal calibrator, and refusal thresholds on dates whose future outcomes were used to fit/calibrate them.
- **Fix**: Added an explicit guard in `TrustPriceEngine.valuate()` rejecting any `as_of_date < DEFAULT_CAL_END_DATE` (`2025-07-14`) across `/api/valuate`, `/api/batch`, `/api/stress`, and the CLI, with boundary tests at `2025-07-13` (rejected) and `2025-07-14` (accepted).

## Entry 5 — Same-Day Outcome Look-Ahead in API ACI State (Step 6)
- **What**: `TrustPriceEngine.build_from_seed()` updated `aci_updater` on `2025-12-30`'s own 17 trade outcomes and then labelled that post-update state `aci_state_as_of_date = 2025-12-30`.
- **How found**: Diagnosed why `conformal_aci` returned `MANUAL_REVIEW` for all 107 active bonds at `2025-12-30` while walk-forward evaluation reported `11.8%` refusal on `2025-12-30`.
- **Effect**: API valuations on `2025-12-30` used `2025-12-30`'s own outcomes (which pushed `alpha_80` and `alpha_90` to `0.005` and widened all 107 bonds past `144.78` bps), disagreeing with walk-forward evaluation.
- **Fix**: Restricted `aci.update(...)` in `TrustPriceEngine.build_from_seed()` to `d < aci_state_date` (`2025-12-30`), and added tests verifying exact agreement with walk-forward evaluation and invariance to same-day/future outcomes.

## Entry 6 — Hardcoded 2024–2025 Dates & Missing Custom-CSV Training Workflow (Step 8 Audit)
- **What**: `TrustPriceEngine` only exposed `build_from_seed()` and hardcoded `DEFAULT_TRAIN_END_DATE` (`2025-02-24`) and `DEFAULT_CAL_END_DATE` (`2025-07-14`), preventing evaluators from training, calibrating, and valuing on custom CSVs with different date ranges (e.g. `2022–2023`).
- **How found**: Caught during Step 8 hostile audit and reproduced by `test_adversarial_custom_2022_2023_dataset_workflow_supported`.
- **Fix**: Added `TrustPriceEngine.build_from_dataset()` (deriving chronological splits from the dataset's own unique dates, validating minimum data requirements, and preserving `is_synthetic_data=False`), `cli.py evaluate-csv`, `examples/custom_market/` (`2022–2023`), curve upper-bound/`STALE_CURVE` checks, and artifact load warning logs.

## Entry 7 — Near-Constant ML Model Could Return `QUOTE` on Small Training Sets (Step 8 Review)
- **What**: On the 36-trade `examples/custom_market/` training set, `min_samples_leaf=20` prevented any tree split (`36 < 2*20`), causing the ML model to output a constant `92.6521` bps spread while `CORP-HC-1` still returned `QUOTE`.
- **How found**: Caught by inspecting the `evaluate-csv` CLI output JSON.
- **Fix**: Added `limited_training_data` check on `train` (`len(train_df) < 2 * min_samples_leaf` or `std(raw_train_preds) < 1.0` bps), forcing `MANUAL_REVIEW` (`INDICATIVE_ONLY`) with reason code `LIMITED_TRAINING_DATA`, and invalidated older artifacts lacking this field.

## Entry 8 — Unverified `min_samples_leaf=20` Claim & `2 * min_samples_leaf` Missing 1-Split Example (Step 8)
- **What**: Claimed without checking that `min_samples_leaf=20` made the ML model constant on `examples/custom_market/` (`36` train rows), and the `2 * min_samples_leaf` (`30`) threshold still allowed `CORP-HC-1` to return `QUOTE` even though `36` rows only allowed 1 split per tree and tuning tied with 0 splits.
- **How found**: Diagnostics showed `best_params` actually had `min_samples_leaf=15`, `150` trees with `1` split each, and `std(raw_train_preds) = 31.02` bps, with both example bonds falling in the same `92.6521` bps leaf.
- **Fix**: Raised the threshold to `4 * min_samples_leaf` (`60` rows for `min_samples_leaf=15`), bumped `ARTIFACT_SCHEMA_VERSION = 2` to invalidate older artifacts, and updated tests and docs.







## Entry 9 — Stale UI Results on Error/Input Change & Forced Stress Staleness Override (Phase 1)
- **What**: The AI-written UI kept the previous bond's price, decision, and Passport tab populated after a rejected valuation or input change, always sent `staleness_days_override` in Stress Lab (changing `BOND-0001` from `QUOTE_WITH_CAUTION` to `QUOTE` even at zero shock/notches), and used a green banner even when `processed_count == 0`.
- **How found**: Caught during manual testing of the running web UI.
- **Fix**: Added request-counter invalidation and input-change clearing in `ValuationDesk`, `StressLab`, and `CsvUpload`, added an opt-in `"Override staleness"` checkbox (off by default, omitting `staleness_days_override` when unchecked), and differentiated red/amber/green CSV status banners.
