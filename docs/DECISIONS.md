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

