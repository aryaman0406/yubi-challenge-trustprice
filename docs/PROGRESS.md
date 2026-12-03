# TrustPrice Build Progress

- **Step 0 (Item 1 — Project rules & repo setup)**: Completed (`e413f8f`). Saved `.agents/rules/yubi.md`, `.gitignore`, initialized `main`, connected `origin` (`https://github.com/aryaman0406/yubi-challenge-trustprice.git`).
- **Step 1 (Prompt 1 — Plan & skeleton)**: Completed (`6412b5c`, `52d8e28`). GitHub Actions CI run #1 is **green** (total runtime `1m 1s`, within the 180s budget). Docker build, `make test`, `make run`, and `eval_sample` are verified in GitHub Actions (not run locally on Windows).
- **Step 2 (Prompt 2 — Bond math)**: Completed. Implemented `src/trustprice/bonds/{daycount,curve,schedule,pricing}.py` with 11 unit/invariant/hand-worked tests (`13 passed` locally) and two examples verified in a spreadsheet by user.
- **Next step**: Prompt 3 (synthetic market and data contract).
