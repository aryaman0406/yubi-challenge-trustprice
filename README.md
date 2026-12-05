# TrustPrice

**Yubi Engineering Campus Challenge — Problem 2: Illiquid Asset Valuation & Uncertainty Calibration**

TrustPrice values non-actively traded fixed-income bonds, produces calibrated uncertainty intervals, and refuses to quote (`MANUAL_REVIEW`) when comparable evidence is insufficient or unfamiliar.

> **Synthetic Data Notice:** The demonstration market dataset and default evaluations are **synthetic** and explicitly labelled as such across code, API responses, UI, and documentation.

## Requirements

- **Containerized workflow (recommended)**: **Docker** and **`make`**
- **Local CLI without Docker**: Python `3.11` with exact pinned dependencies from `requirements.lock`

## Architecture & Execution Flow

1. **Bond Math (`src/trustprice/bonds`)**: Deterministic cash-flow schedules, day-count conventions (`ACT/365F`, `30/360`, `ACT/ACT ISDA`), accrued interest, clean/dirty pricing from a government zero curve plus spread, bracketed root-finding (`brentq`) for spread, modified duration, and DV01.
2. **Data Contract & Synthetic Market (`src/trustprice/data`)**: 6-stream seeded synthetic bond market with sparse/noisy trades and validated CSV schema for evaluator datasets, split strictly in time order (`train`, `calibration`, `test`).
3. **Spread Model (`src/trustprice/models`)**: Comparable-bond matrix baseline with Pool Adjacent Violators (PAVA) rating-monotonicity projection, plus monotonic gradient-boosted spread model (`HistGradientBoostingRegressor` with `early_stopping=False`).
4. **Uncertainty & Refusal (`src/trustprice/uncertainty`)**: Normalized split conformal prediction with staleness scaling, Adaptive Conformal Inference (`conformal_aci`), uncalibrated quantile baseline, and a three-way decision policy (`QUOTE`, `QUOTE_WITH_CAUTION`, `MANUAL_REVIEW`).
5. **API & Web UI (`src/trustprice/api`, `src/web`)**: FastAPI service on port `8000` serving the valuation API and a locally bundled React + TypeScript + Vite + Recharts UI (zero external network assets).

## Quick Start (One Command)

```bash
make run
```

This builds the multi-stage Docker image, runs `python -m trustprice.eval_sample` (`seed=42`), and serves the API and UI on `http://localhost:8000`. In GitHub Actions CI (`ubuntu-24.04`), the uncached `make run` + `eval_sample` + health-check step is gated at `<= 180s` (observed full CI workflows ran in `1m 1s`–`2m 42s`, including tests).

The `http://localhost:8000` UI provides five views with dark/light mode:
- **Valuation Desk**: single-bond pricing, interval bands (`80%`/`90%`/`95%`), decision badge, and comparable trades.
- **Passport**: full auditable valuation passport JSON, hashes, and reason codes.
- **Stress Lab**: non-mutating spread shock (`+300 bps` / custom) comparison with stated assumptions.
- **Model Health**: walk-forward accuracy, coverage, and refusal summaries.
- **CSV Upload**: batch valuation with row-level validation and CSV formula-injection protection.

## Testing, Benchmarks & Custom CSV Commands

- **Run the test suite in Docker**:
  ```bash
  make test
  ```
- **Run the full benchmark suite in Docker** *(warning: `make bench` can take longer than 30 minutes due to 5-seed evaluation plus scale profiling, and is not part of `make run`)*:
  ```bash
  make bench
  ```
- **Bring Your Own Data (Custom CSV CLI)**:
  > **Illustrative Sample Notice:** `examples/custom_market/` is an **illustrative synthetic sample** for testing the CLI pipeline and is **not real market data**.

  ```bash
  python -m trustprice.cli evaluate-csv \
    --bonds examples/custom_market/bonds.csv \
    --trades examples/custom_market/trades.csv \
    --curves examples/custom_market/curves.csv \
    --rating-events examples/custom_market/rating_events.csv \
    --batch examples/custom_market/batch_val.csv \
    --output /tmp/custom_valuations.json
  ```
  Outputs from custom CSVs are labelled `is_synthetic_data: false`. Minimum data limits (`>= 12` solved trades, `>= 6` unique dates, `>= 10` train trades, `>= 1` calibration trade) only allow execution and **do not imply reliable estimates**. Exact finite-sample conformal quantiles require at least **`4`**, **`9`**, and **`19`** calibration trades for **80%**, **90%**, and **95%** coverage; smaller calibration pools return `null` bounds with `INSUFFICIENT_CALIBRATION` and `MANUAL_REVIEW`. Training sets below `4 * min_samples_leaf` (`< 60` rows) or with near-constant raw predictions (`std < 1.0` bps) trigger `LIMITED_TRAINING_DATA` and `MANUAL_REVIEW` (`INDICATIVE_ONLY`).

## Limitations

- **Synthetic demonstration data**: Default models, calibration, and benchmarks use a synthetic bond market rather than live market feeds.
- **Observed ACI coverage slightly below target on fresh seeds**: Across 5 unseen seeds (`1001`–`1005`), observed-trade `conformal_aci` 90% coverage ranged from `87.94%` to `89.86%` (mean `88.96%`). Coverage is not guaranteed under abrupt regime shifts, and ACI `alpha_t` can oscillate (`alpha_t` instability) during/after stress.
- **Refusal under stress**: On `seed 1001` `during_stress`, `92.00%` refusal yielded `-6.70 bps` error reduction vs. random refusal (worse than random on the small remaining accepted slice).
- **ML vs. baseline**: On `seed 1004` `truth/semi_liquid`, ML MAE (`22.58 bps`) lost to the matrix baseline (`22.09 bps`).
- **Scaling bottleneck**: `predict_ladder` scales superlinearly (`3.47x` from `1x` to `2x`, `n_bonds=120 -> 240` under `cProfile` + `tracemalloc`); `4x` (`n_bonds=480`) and `10x` (`n_bonds=1200`) builds exceeded the 30-minute cap and were marked `INCOMPLETE` in `docs/BENCHMARKS.md`.
