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

## Bring Your Own Data (Custom CSV Workflow)

> **Illustrative Sample Notice:** The files in `examples/custom_market/` are an **illustrative synthetic sample** for testing the CLI pipeline and are **not real market data**.

To train and calibrate on your own CSV files (`bonds.csv`, `trades.csv`, `curves.csv`, optional `rating_events.csv`) and valuate a batch CSV (outputs are labelled `is_synthetic_data: false`).

*Minimum data note:* The hard minimum data limits (`>= 12` solved trades, `>= 6` unique dates, `>= 10` train trades, `>= 1` calibration trade) only allow the pipeline to execute and **do not imply reliable estimates**. Exact finite-sample conformal quantiles require at least **`4`**, **`9`**, and **`19`** calibration trades for **80%**, **90%**, and **95%** coverage respectively; smaller calibration sets return `null` bounds with `INSUFFICIENT_CALIBRATION` and `MANUAL_REVIEW`. Training sets below `4 * min_samples_leaf` (`< 60` rows) trigger `LIMITED_TRAINING_DATA` and `MANUAL_REVIEW` (`INDICATIVE_ONLY`), so both bonds in the 36-train-row illustrative sample below return `MANUAL_REVIEW`.

```bash
python -m trustprice.cli evaluate-csv \
  --bonds examples/custom_market/bonds.csv \
  --trades examples/custom_market/trades.csv \
  --curves examples/custom_market/curves.csv \
  --rating-events examples/custom_market/rating_events.csv \
  --batch examples/custom_market/batch_val.csv \
  --output /tmp/custom_valuations.json
```
