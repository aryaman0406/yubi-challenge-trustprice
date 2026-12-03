# TrustPrice

**Yubi Engineering Campus Challenge — Problem 2: Illiquid Asset Valuation & Uncertainty Calibration**

TrustPrice values non-actively traded fixed-income bonds, produces calibrated uncertainty intervals, and refuses to quote (`MANUAL_REVIEW`) when comparable evidence is insufficient or unfamiliar.

> **Synthetic Data Notice:** The demonstration market dataset and evaluations are **synthetic** and explicitly labelled as such across code, API responses, UI, and documentation.

## Architecture & Execution Flow

1. **Bond Math (`src/trustprice/bonds`)**: Deterministic cash-flow schedules, day-count conventions (`ACT/365F`, `30/360`, `ACT/ACT ISDA`), accrued interest, clean/dirty pricing from a government zero curve plus spread, bracketed root-finding for spread, modified duration, and DV01. *(Implemented in Step 2)*
2. **Data Contract & Synthetic Market (`src/trustprice/data`)**: Seeded synthetic bond market with sparse/noisy trades and validated CSV schema for evaluator datasets, split strictly by time (`train`, `calibration`, `test`). *(Implemented in Step 3)*
3. **Spread Model (`src/trustprice/models`)**: Comparable-bond matrix baseline and monotonic gradient-boosted spread model. *(Implemented in Step 4)*
4. **Uncertainty & Refusal (`src/trustprice/uncertainty`)**: Normalised split conformal prediction with staleness scaling, adaptive conformal inference, and three-way decision policy (`QUOTE`, `QUOTE_WITH_CAUTION`, `MANUAL_REVIEW`). *(Implemented in Steps 5–6)*
5. **API & Web UI (`src/trustprice/api`, `src/web`)**: FastAPI service on port `8000` serving the valuation API and locally bundled React + TypeScript + Vite + Recharts UI.

## Quick Start (One Command)

With Docker installed and running:

```bash
make run
```

This builds the multi-stage Docker image, runs the sample evaluation (`python -m trustprice.eval_sample`), and serves the API and UI on `http://localhost:8000`.

To run the automated test suite inside Docker:

```bash
make test
```
