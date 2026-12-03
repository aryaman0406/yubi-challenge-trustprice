# TrustPrice — Yubi Challenge Problem 2 Rules

Project: TrustPrice, for Yubi Challenge Problem 2: Illiquid Asset Valuation & Uncertainty Calibration.
Required layout: `README.md`, `SUBMISSION.md`, `Dockerfile`, `Makefile`, `src/`, `tests/`, `docs/`.

Rules:
- Python 3.11 with type hints; small modules; pure functions for finance math.
- Pin every dependency exactly. No unpinned installs. No network calls at runtime or from UI assets.
- Deterministic: all randomness uses an explicit seed.
- Never hardcode outputs, use lookup tables of answers, or tune on the test set.
- No future information in features, training or calibration.
- Synthetic data must be labelled synthetic in code, UI and docs.
- Every feature ships with tests. Never weaken or delete a test to make it pass.
- Never invent benchmark numbers. Report only what a script produced.
- When you or I find a mistake you made, append it to `docs/AI_LOG.md`: what, how found, fix.
- Explain each design decision in `docs/DECISIONS.md` in simple language.
- Commit and push only after a step's tests and checks pass. Never force push. Never commit secrets.
