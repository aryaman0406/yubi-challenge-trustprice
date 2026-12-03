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

