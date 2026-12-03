# Design Decisions

## Step 1: Stack, Pinned Dependencies, and Build Pipeline

- **Python 3.11 + FastAPI + scikit-learn**: FastAPI provides typed request/response validation and static asset serving on a single port (`8000`), while NumPy, pandas, SciPy, and scikit-learn cover deterministic bond math and tabular spread modelling without external runtime network calls.
- **Exact Pinned Lockfiles (`requirements.lock` and `package-lock.json`)**: All direct Python dependencies are pinned in `requirements.in` and compiled with `uv pip compile --universal --python-version 3.11 --generate-hashes` into `requirements.lock` so `pip install --require-hashes` works identically on both Windows (local Python 3.11 conda env) and Linux (Docker).
- **Multi-stage Docker Build with Digest-Pinned Base Images**: `node:22-slim` builds the React/Vite UI into static assets, and `python:3.11-slim` runs only the Python runtime and built assets. Both base images are pinned by their exact SHA-256 manifest digests from Docker Hub.
- **Container Entrypoint Fails Fast on Evaluation Error**: The container runs `python -m trustprice.eval_sample` before starting `uvicorn`, so any failure in the sample evaluation exits non-zero immediately.
- **GitHub Actions CI**: Because Docker is not installed on the local development machine, GitHub Actions (`ubuntu-24.04` runner, actions pinned by commit SHA) runs `make test` and times an uncached `make run` (failing if it exceeds 180 seconds).
