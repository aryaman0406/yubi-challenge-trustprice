# AI Assistance Audit Log

Real mistakes, flawed assumptions, or bugs caught during development are appended here with: **What**, **How found**, and **Fix**.

## Entry 1 — Stress Window Overlapping Calibration Period (Planning Flaw)
- **What**: The initial Prompt 3 plan placed the synthetic stress regime at calendar days `540–610` while the calibration split ran to day `560`, which would have leaked stress-regime observations into conformal calibration and left no clean pre-stress test baseline.
- **How found**: Caught during plan review before implementation of Step 3.
- **Fix**: Moved the stress window to calendar days `600–660` (`2025-08-23` to `2025-10-22`), placing it strictly inside the test period (`>= day 560`, `2025-07-14`) with normal test business days both before (`30` days) and after (`49` days) stress (`43` days).
