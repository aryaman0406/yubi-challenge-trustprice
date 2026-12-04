# TrustPrice Benchmarks

Generated strictly by `python -m trustprice.bench_full` with all model, conformal, ACI, and refusal settings frozen.

## Environment & Provenance

- **Generated (UTC)**: 2026-12-04 07:53:09 UTC
- **Benchmarked Commit SHA**: `f487f2ef85d0f9ca2b4065e7554e6963826999c8`
- **Working Tree Uncommitted Changes Beyond Benchmark Files**: None (clean except benchmark additions)
- **OS**: `Windows-10-10.0.26300-SP0`
- **CPU**: `Intel64 Family 6 Model 186 Stepping 2, GenuineIntel` (12 logical cores)
- **Total RAM**: `15.70 GB`
- **Python**: `3.11.18`
- **Packages**: `numpy==2.4.6`, `pandas==3.1.2`, `scipy==1.17.1`, `scikit-learn==1.9.1`, `fastapi==0.165.0`, `pydantic==2.14.4`
- **Prior Development Seeds (reference only, excluded from new-seed summary)**: `[42, 101, 202, 303]`
- **New Unseen Evaluation Seeds**: `[1001, 1002, 1003, 1004, 1005]` (`n_bonds=120`)

## Per-Seed Evaluation (Unseen Seeds)

### Seed 1001 (elapsed 152.2s)

#### Spread Accuracy — Observed Test Trades

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 1786 | 27.65 | 20.55 | -7.10 | 38.52 | 31.76 |
| liquid | 1372 | 26.28 | 18.21 | -8.07 | 36.55 | 29.44 |
| semi_liquid | 361 | 29.78 | 26.46 | -3.32 | 41.14 | 36.29 |
| illiquid | 53 | 48.70 | 40.63 | -8.07 | 62.27 | 50.79 |
| cold_start | 298 | 28.43 | 21.18 | -7.25 | 38.99 | 32.24 |
| normal | 1161 | 19.53 | 15.14 | -4.39 | 27.84 | 24.98 |
| stress | 625 | 42.74 | 30.59 | -12.15 | 52.91 | 41.50 |

#### Spread Accuracy — Hidden Evaluation Truth

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 13226 | 31.08 | 24.26 | -6.82 | 43.61 | 35.71 |
| liquid | 3877 | 23.14 | 14.81 | -8.33 | 30.57 | 21.64 |
| semi_liquid | 5385 | 27.09 | 22.57 | -4.52 | 37.72 | 31.16 |
| illiquid | 3964 | 44.27 | 35.81 | -8.46 | 59.16 | 49.77 |
| never_traded | 1248 | 36.74 | 33.48 | -3.26 | 50.25 | 44.63 |
| cold_start | 2286 | 32.62 | 25.97 | -6.65 | 44.72 | 36.33 |
| normal | 8533 | 18.72 | 14.94 | -3.78 | 24.16 | 20.49 |
| stress | 4693 | 53.56 | 41.22 | -12.34 | 65.57 | 53.20 |

#### Uncertainty Calibration — Observed Test Trades (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 1786 | 0 | 67.64% | 80% | 50.31 | 114.01 |
| quantile | 90% | 1786 | 0 | 79.73% | 90% | 69.06 | 157.99 |
| quantile | 95% | 1786 | 0 | 88.30% | 95% | 96.11 | 213.93 |
| conformal_static | 80% | 1786 | 0 | 72.12% | 80% | 47.91 | 109.08 |
| conformal_static | 90% | 1786 | 0 | 82.47% | 90% | 65.64 | 150.69 |
| conformal_static | 95% | 1786 | 0 | 90.03% | 95% | 89.31 | 201.16 |
| conformal_aci | 80% | 1786 | 0 | 79.96% | 80% | 77.95 | 117.97 |
| conformal_aci | 90% | 1786 | 0 | 89.42% | 90% | 123.30 | 174.43 |
| conformal_aci | 95% | 1786 | 0 | 93.90% | 95% | 158.88 | 231.80 |

#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 13226 | 0 | 72.38% | 80% | 66.38 | 127.00 |
| quantile | 90% | 13226 | 0 | 82.30% | 90% | 87.62 | 160.20 |
| quantile | 95% | 13226 | 0 | 89.80% | 95% | 115.88 | 196.53 |
| conformal_static | 80% | 13226 | 0 | 76.86% | 80% | 75.03 | 124.99 |
| conformal_static | 90% | 13226 | 0 | 87.43% | 90% | 105.32 | 157.58 |
| conformal_static | 95% | 13226 | 0 | 92.63% | 95% | 131.01 | 194.63 |
| conformal_aci | 80% | 13226 | 0 | 86.53% | 80% | 107.47 | 128.97 |
| conformal_aci | 90% | 13226 | 0 | 93.45% | 90% | 152.69 | 175.38 |
| conformal_aci | 95% | 13226 | 0 | 96.61% | 95% | 187.70 | 210.86 |

#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)

| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 1786 | 768 | 43.00% | 20.55 | 13.92 | 20.64 | +6.72 |
| before_stress | 444 | 82 | 18.47% | 14.78 | 12.28 | 14.59 | +2.31 |
| during_stress | 625 | 575 | 92.00% | 30.59 | 37.15 | 30.45 | -6.70 |
| after_stress | 717 | 111 | 15.48% | 15.36 | 12.98 | 15.27 | +2.29 |

### Seed 1002 (elapsed 191.1s)

#### Spread Accuracy — Observed Test Trades

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2189 | 22.24 | 18.45 | -3.79 | 34.40 | 30.64 |
| liquid | 1882 | 20.50 | 16.70 | -3.80 | 31.88 | 28.47 |
| semi_liquid | 272 | 29.61 | 26.96 | -2.65 | 42.90 | 38.57 |
| illiquid | 35 | 58.96 | 46.56 | -12.40 | 71.02 | 59.63 |
| cold_start | 313 | 24.78 | 21.11 | -3.67 | 36.81 | 33.63 |
| normal | 1396 | 16.39 | 12.95 | -3.44 | 26.58 | 24.07 |
| stress | 793 | 32.55 | 28.13 | -4.42 | 44.97 | 39.64 |

#### Spread Accuracy — Hidden Evaluation Truth

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 13117 | 28.61 | 21.90 | -6.71 | 40.79 | 33.20 |
| liquid | 5342 | 17.43 | 13.28 | -4.15 | 24.15 | 19.75 |
| semi_liquid | 4343 | 25.44 | 21.52 | -3.92 | 36.95 | 30.87 |
| illiquid | 3432 | 50.04 | 35.81 | -14.23 | 61.02 | 48.98 |
| never_traded | 1181 | 31.86 | 29.94 | -1.92 | 41.67 | 39.86 |
| cold_start | 2254 | 34.22 | 27.39 | -6.83 | 47.52 | 39.90 |
| normal | 8449 | 21.30 | 14.45 | -6.85 | 29.86 | 21.52 |
| stress | 4668 | 41.84 | 35.39 | -6.45 | 55.33 | 47.52 |

#### Uncertainty Calibration — Observed Test Trades (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 2189 | 0 | 69.76% | 80% | 41.77 | 103.92 |
| quantile | 90% | 2189 | 0 | 81.86% | 90% | 61.13 | 147.28 |
| quantile | 95% | 2189 | 0 | 89.68% | 95% | 88.11 | 207.68 |
| conformal_static | 80% | 2189 | 0 | 71.95% | 80% | 42.30 | 104.32 |
| conformal_static | 90% | 2189 | 0 | 82.28% | 90% | 57.11 | 145.99 |
| conformal_static | 95% | 2189 | 0 | 90.77% | 95% | 79.58 | 197.89 |
| conformal_aci | 80% | 2189 | 0 | 78.39% | 80% | 68.89 | 111.99 |
| conformal_aci | 90% | 2189 | 0 | 88.67% | 90% | 95.48 | 153.88 |
| conformal_aci | 95% | 2189 | 0 | 94.20% | 95% | 120.41 | 207.70 |

#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 13117 | 0 | 75.31% | 80% | 60.68 | 112.73 |
| quantile | 90% | 13117 | 0 | 85.30% | 90% | 83.63 | 151.01 |
| quantile | 95% | 13117 | 0 | 91.55% | 95% | 112.87 | 196.01 |
| conformal_static | 80% | 13117 | 0 | 77.86% | 80% | 72.50 | 114.85 |
| conformal_static | 90% | 13117 | 0 | 85.47% | 90% | 90.09 | 143.59 |
| conformal_static | 95% | 13117 | 0 | 93.44% | 95% | 122.59 | 166.47 |
| conformal_aci | 80% | 13117 | 0 | 85.20% | 80% | 96.05 | 114.43 |
| conformal_aci | 90% | 13117 | 0 | 93.02% | 90% | 125.44 | 143.48 |
| conformal_aci | 95% | 13117 | 0 | 96.35% | 95% | 151.85 | 172.73 |

#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)

| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2189 | 812 | 37.09% | 18.45 | 13.61 | 18.50 | +4.90 |
| before_stress | 528 | 50 | 9.47% | 11.22 | 10.83 | 11.17 | +0.34 |
| during_stress | 793 | 609 | 76.80% | 28.13 | 26.50 | 27.83 | +1.33 |
| after_stress | 868 | 153 | 17.63% | 14.00 | 12.14 | 13.97 | +1.83 |

### Seed 1003 (elapsed 136.1s)

#### Spread Accuracy — Observed Test Trades

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2046 | 23.97 | 18.99 | -4.98 | 36.76 | 32.34 |
| liquid | 1777 | 21.15 | 16.75 | -4.40 | 32.32 | 28.78 |
| semi_liquid | 198 | 38.54 | 29.51 | -9.03 | 54.81 | 45.87 |
| illiquid | 71 | 53.84 | 45.63 | -8.21 | 66.47 | 59.62 |
| cold_start | 378 | 20.82 | 18.07 | -2.75 | 31.40 | 28.60 |
| normal | 1308 | 17.85 | 13.16 | -4.69 | 27.50 | 23.30 |
| stress | 738 | 34.82 | 29.33 | -5.49 | 49.05 | 44.03 |

#### Spread Accuracy — Hidden Evaluation Truth

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 13118 | 32.78 | 20.96 | -11.82 | 44.95 | 31.52 |
| liquid | 5042 | 18.31 | 13.64 | -4.67 | 25.93 | 21.34 |
| semi_liquid | 3836 | 30.99 | 20.97 | -10.02 | 41.80 | 30.53 |
| illiquid | 4240 | 51.61 | 29.65 | -21.96 | 62.22 | 41.10 |
| never_traded | 1220 | 30.59 | 23.82 | -6.77 | 42.32 | 34.28 |
| cold_start | 2222 | 27.39 | 19.99 | -7.40 | 39.21 | 29.91 |
| normal | 8436 | 26.40 | 15.34 | -11.06 | 35.20 | 22.80 |
| stress | 4682 | 44.27 | 31.08 | -13.19 | 58.56 | 42.98 |

#### Uncertainty Calibration — Observed Test Trades (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 2046 | 0 | 72.68% | 80% | 44.74 | 108.87 |
| quantile | 90% | 2046 | 0 | 85.14% | 90% | 67.35 | 157.48 |
| quantile | 95% | 2046 | 0 | 91.64% | 95% | 102.46 | 223.82 |
| conformal_static | 80% | 2046 | 0 | 72.29% | 80% | 43.12 | 108.35 |
| conformal_static | 90% | 2046 | 0 | 83.87% | 90% | 61.33 | 154.59 |
| conformal_static | 95% | 2046 | 0 | 90.47% | 95% | 82.38 | 218.91 |
| conformal_aci | 80% | 2046 | 0 | 79.37% | 80% | 75.98 | 121.00 |
| conformal_aci | 90% | 2046 | 0 | 88.91% | 90% | 102.62 | 163.98 |
| conformal_aci | 95% | 2046 | 0 | 93.55% | 95% | 135.11 | 226.87 |

#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 13118 | 0 | 79.92% | 80% | 67.59 | 111.50 |
| quantile | 90% | 13118 | 0 | 89.72% | 90% | 96.03 | 146.32 |
| quantile | 95% | 13118 | 0 | 94.56% | 95% | 129.91 | 190.07 |
| conformal_static | 80% | 13118 | 0 | 80.61% | 80% | 76.49 | 113.68 |
| conformal_static | 90% | 13118 | 0 | 91.04% | 90% | 120.89 | 155.01 |
| conformal_static | 95% | 13118 | 0 | 95.11% | 95% | 152.99 | 190.93 |
| conformal_aci | 80% | 13118 | 0 | 88.42% | 80% | 117.82 | 135.31 |
| conformal_aci | 90% | 13118 | 0 | 94.32% | 90% | 157.31 | 176.57 |
| conformal_aci | 95% | 13118 | 0 | 97.30% | 95% | 201.60 | 221.40 |

#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)

| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2046 | 521 | 25.46% | 18.99 | 15.42 | 18.98 | +3.55 |
| before_stress | 537 | 75 | 13.97% | 12.57 | 11.46 | 12.56 | +1.10 |
| during_stress | 738 | 289 | 39.16% | 29.33 | 24.43 | 29.79 | +5.36 |
| after_stress | 771 | 157 | 20.36% | 13.56 | 11.82 | 13.58 | +1.76 |

### Seed 1004 (elapsed 63.8s)

#### Spread Accuracy — Observed Test Trades

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 1598 | 24.30 | 22.62 | -1.68 | 35.35 | 33.88 |
| liquid | 1218 | 22.25 | 20.41 | -1.84 | 32.44 | 30.98 |
| semi_liquid | 321 | 27.97 | 27.83 | -0.14 | 38.59 | 37.84 |
| illiquid | 59 | 46.66 | 39.93 | -6.73 | 63.32 | 59.13 |
| cold_start | 252 | 26.86 | 25.31 | -1.55 | 38.75 | 37.82 |
| normal | 1026 | 20.52 | 19.13 | -1.39 | 30.31 | 29.27 |
| stress | 572 | 31.09 | 28.89 | -2.20 | 42.93 | 40.88 |

#### Spread Accuracy — Hidden Evaluation Truth

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 13357 | 26.72 | 23.57 | -3.15 | 36.18 | 32.05 |
| liquid | 3466 | 18.56 | 17.33 | -1.23 | 23.65 | 22.51 |
| semi_liquid | 4961 | 22.09 | 22.58 | +0.49 | 29.68 | 29.38 |
| illiquid | 4930 | 37.13 | 28.94 | -8.19 | 47.61 | 39.48 |
| never_traded | 1342 | 27.58 | 22.42 | -5.16 | 36.24 | 29.27 |
| cold_start | 2289 | 23.55 | 22.76 | -0.79 | 31.48 | 30.04 |
| normal | 8631 | 20.58 | 18.96 | -1.62 | 26.44 | 24.39 |
| stress | 4726 | 37.94 | 31.98 | -5.96 | 49.23 | 42.62 |

#### Uncertainty Calibration — Observed Test Trades (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 1598 | 0 | 60.14% | 80% | 46.61 | 122.00 |
| quantile | 90% | 1598 | 0 | 73.03% | 90% | 66.52 | 174.13 |
| quantile | 95% | 1598 | 0 | 86.30% | 95% | 97.81 | 225.75 |
| conformal_static | 80% | 1598 | 0 | 74.78% | 80% | 60.55 | 115.39 |
| conformal_static | 90% | 1598 | 0 | 87.36% | 90% | 83.97 | 154.06 |
| conformal_static | 95% | 1598 | 0 | 93.12% | 95% | 106.61 | 208.55 |
| conformal_aci | 80% | 1598 | 0 | 80.04% | 80% | 72.90 | 116.83 |
| conformal_aci | 90% | 1598 | 0 | 89.86% | 90% | 101.61 | 158.22 |
| conformal_aci | 95% | 1598 | 0 | 94.68% | 95% | 129.84 | 209.49 |

#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 13357 | 0 | 68.71% | 80% | 67.59 | 113.45 |
| quantile | 90% | 13357 | 0 | 79.80% | 90% | 87.29 | 140.87 |
| quantile | 95% | 13357 | 0 | 89.67% | 95% | 117.62 | 167.64 |
| conformal_static | 80% | 13357 | 0 | 85.28% | 80% | 95.03 | 120.01 |
| conformal_static | 90% | 13357 | 0 | 93.55% | 90% | 130.47 | 152.15 |
| conformal_static | 95% | 13357 | 0 | 97.21% | 95% | 165.74 | 186.52 |
| conformal_aci | 80% | 13357 | 0 | 88.87% | 80% | 107.02 | 123.39 |
| conformal_aci | 90% | 13357 | 0 | 95.52% | 90% | 142.97 | 154.13 |
| conformal_aci | 95% | 13357 | 0 | 98.28% | 95% | 183.79 | 193.02 |

#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)

| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 1598 | 438 | 27.41% | 22.62 | 20.77 | 22.52 | +1.75 |
| before_stress | 406 | 39 | 9.61% | 15.81 | 15.46 | 15.83 | +0.37 |
| during_stress | 572 | 235 | 41.08% | 28.89 | 26.55 | 28.63 | +2.08 |
| after_stress | 620 | 164 | 26.45% | 21.30 | 20.77 | 21.21 | +0.44 |

### Seed 1005 (elapsed 75.3s)

#### Spread Accuracy — Observed Test Trades

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2082 | 27.65 | 21.00 | -6.65 | 39.85 | 33.54 |
| liquid | 1794 | 25.51 | 18.83 | -6.68 | 36.89 | 30.56 |
| semi_liquid | 258 | 38.99 | 32.68 | -6.31 | 52.22 | 45.81 |
| illiquid | 30 | 58.23 | 50.26 | -7.97 | 73.36 | 64.56 |
| cold_start | 428 | 30.76 | 25.88 | -4.88 | 42.76 | 38.91 |
| normal | 1339 | 16.84 | 14.14 | -2.70 | 27.70 | 26.13 |
| stress | 743 | 47.13 | 33.36 | -13.77 | 55.37 | 43.84 |

#### Spread Accuracy — Hidden Evaluation Truth

| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 12438 | 34.63 | 26.73 | -7.90 | 47.80 | 39.91 |
| liquid | 5186 | 23.41 | 16.40 | -7.01 | 32.51 | 25.76 |
| semi_liquid | 4294 | 32.89 | 28.47 | -4.42 | 44.49 | 39.18 |
| illiquid | 2958 | 56.82 | 42.34 | -14.48 | 69.87 | 57.48 |
| never_traded | 1305 | 47.31 | 40.89 | -6.42 | 59.60 | 54.18 |
| cold_start | 2227 | 33.72 | 27.46 | -6.26 | 45.26 | 39.35 |
| normal | 7984 | 18.01 | 14.32 | -3.69 | 23.40 | 20.59 |
| stress | 4454 | 64.41 | 48.99 | -15.42 | 73.48 | 60.72 |

#### Uncertainty Calibration — Observed Test Trades (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 2082 | 0 | 65.51% | 80% | 45.87 | 122.23 |
| quantile | 90% | 2082 | 0 | 78.48% | 90% | 71.86 | 176.22 |
| quantile | 95% | 2082 | 0 | 88.81% | 95% | 107.90 | 230.63 |
| conformal_static | 80% | 2082 | 0 | 64.65% | 80% | 37.58 | 130.63 |
| conformal_static | 90% | 2082 | 0 | 75.36% | 90% | 54.78 | 189.17 |
| conformal_static | 95% | 2082 | 0 | 85.21% | 95% | 81.15 | 250.88 |
| conformal_aci | 80% | 2082 | 0 | 78.34% | 80% | 84.80 | 133.36 |
| conformal_aci | 90% | 2082 | 0 | 87.94% | 90% | 108.05 | 175.91 |
| conformal_aci | 95% | 2082 | 0 | 93.18% | 95% | 134.14 | 239.67 |

#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)

| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quantile | 80% | 12438 | 0 | 68.26% | 80% | 60.47 | 141.49 |
| quantile | 90% | 12438 | 0 | 78.73% | 90% | 92.38 | 199.84 |
| quantile | 95% | 12438 | 0 | 87.67% | 95% | 128.46 | 254.04 |
| conformal_static | 80% | 12438 | 0 | 65.88% | 80% | 56.85 | 156.28 |
| conformal_static | 90% | 12438 | 0 | 76.82% | 90% | 84.52 | 207.87 |
| conformal_static | 95% | 12438 | 0 | 86.92% | 95% | 122.09 | 246.25 |
| conformal_aci | 80% | 12438 | 0 | 80.94% | 80% | 108.88 | 146.78 |
| conformal_aci | 90% | 12438 | 0 | 89.49% | 90% | 138.25 | 181.75 |
| conformal_aci | 95% | 12438 | 0 | 93.95% | 95% | 169.47 | 226.63 |

#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)

| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 2082 | 867 | 41.64% | 21.00 | 12.11 | 20.94 | +8.83 |
| before_stress | 553 | 41 | 7.41% | 9.87 | 8.74 | 9.78 | +1.04 |
| during_stress | 743 | 639 | 86.00% | 33.36 | 28.73 | 33.36 | +4.63 |
| after_stress | 786 | 187 | 23.79% | 17.15 | 12.11 | 17.32 | +5.21 |

## 5-Seed Summary (Mean / Min / Max across `[1001, 1002, 1003, 1004, 1005]`)

| Metric | Mean | Min | Max |
| --- | ---: | ---: | ---: |
| Observed Overall Baseline MAE (bps) | 25.16 | 22.24 | 27.65 |
| Observed Overall ML MAE (bps) | 20.32 | 18.45 | 22.62 |
| Observed Normal ML MAE (bps) | 14.90 | 12.95 | 19.13 |
| Observed Stress ML MAE (bps) | 30.06 | 28.13 | 33.36 |
| Truth Overall Baseline MAE (bps) | 30.76 | 26.72 | 34.63 |
| Truth Overall ML MAE (bps) | 23.48 | 20.96 | 26.73 |
| Truth Never-Traded ML MAE (bps) | 30.11 | 22.42 | 40.89 |
| Truth Cold-Start ML MAE (bps) | 24.71 | 19.99 | 27.46 |
| Observed ACI 90% Coverage (%) | 88.96 | 87.94 | 89.86 |
| Observed Static 90% Coverage (%) | 82.27 | 75.36 | 87.36 |
| Observed Quantile 90% Coverage (%) | 79.65 | 73.03 | 85.14 |
| Observed ACI 90% Mean Width (bps) | 106.21 | 95.48 | 123.30 |
| Observed ACI 90% Winkler Score | 165.28 | 153.88 | 175.91 |
| Truth ACI 90% Coverage (%) | 93.16 | 89.49 | 95.52 |
| Overall Refusal Rate (%) | 34.92 | 25.46 | 43.00 |
| Overall Error Reduction vs Random (bps) | 5.15 | 1.75 | 8.83 |

### Where ML Loses to Baseline

- seed 1004: truth/semi_liquid: ML MAE 22.58 > Baseline 22.09

### Where Refusal Does Not Beat Random

- seed 1001 (during_stress): refusal_rate=92.0%, error_reduction_vs_random=-6.7

### Where Coverage Is Below Target (Overall)

- seed 1001 (observed, quantile, 80%): coverage=67.64% < 80%
- seed 1001 (observed, quantile, 90%): coverage=79.73% < 90%
- seed 1001 (observed, quantile, 95%): coverage=88.30% < 95%
- seed 1001 (observed, conformal_static, 80%): coverage=72.12% < 80%
- seed 1001 (observed, conformal_static, 90%): coverage=82.47% < 90%
- seed 1001 (observed, conformal_static, 95%): coverage=90.03% < 95%
- seed 1001 (observed, conformal_aci, 80%): coverage=79.96% < 80%
- seed 1001 (observed, conformal_aci, 90%): coverage=89.42% < 90%
- seed 1001 (observed, conformal_aci, 95%): coverage=93.90% < 95%
- seed 1001 (truth, quantile, 80%): coverage=72.38% < 80%
- seed 1001 (truth, quantile, 90%): coverage=82.30% < 90%
- seed 1001 (truth, quantile, 95%): coverage=89.80% < 95%
- seed 1001 (truth, conformal_static, 80%): coverage=76.86% < 80%
- seed 1001 (truth, conformal_static, 90%): coverage=87.43% < 90%
- seed 1001 (truth, conformal_static, 95%): coverage=92.63% < 95%
- seed 1002 (observed, quantile, 80%): coverage=69.76% < 80%
- seed 1002 (observed, quantile, 90%): coverage=81.86% < 90%
- seed 1002 (observed, quantile, 95%): coverage=89.68% < 95%
- seed 1002 (observed, conformal_static, 80%): coverage=71.95% < 80%
- seed 1002 (observed, conformal_static, 90%): coverage=82.28% < 90%
- seed 1002 (observed, conformal_static, 95%): coverage=90.77% < 95%
- seed 1002 (observed, conformal_aci, 80%): coverage=78.39% < 80%
- seed 1002 (observed, conformal_aci, 90%): coverage=88.67% < 90%
- seed 1002 (observed, conformal_aci, 95%): coverage=94.20% < 95%
- seed 1002 (truth, quantile, 80%): coverage=75.31% < 80%
- seed 1002 (truth, quantile, 90%): coverage=85.30% < 90%
- seed 1002 (truth, quantile, 95%): coverage=91.55% < 95%
- seed 1002 (truth, conformal_static, 80%): coverage=77.86% < 80%
- seed 1002 (truth, conformal_static, 90%): coverage=85.47% < 90%
- seed 1002 (truth, conformal_static, 95%): coverage=93.44% < 95%
- seed 1003 (observed, quantile, 80%): coverage=72.68% < 80%
- seed 1003 (observed, quantile, 90%): coverage=85.14% < 90%
- seed 1003 (observed, quantile, 95%): coverage=91.64% < 95%
- seed 1003 (observed, conformal_static, 80%): coverage=72.29% < 80%
- seed 1003 (observed, conformal_static, 90%): coverage=83.87% < 90%
- seed 1003 (observed, conformal_static, 95%): coverage=90.47% < 95%
- seed 1003 (observed, conformal_aci, 80%): coverage=79.37% < 80%
- seed 1003 (observed, conformal_aci, 90%): coverage=88.91% < 90%
- seed 1003 (observed, conformal_aci, 95%): coverage=93.55% < 95%
- seed 1003 (truth, quantile, 80%): coverage=79.92% < 80%
- seed 1003 (truth, quantile, 90%): coverage=89.72% < 90%
- seed 1003 (truth, quantile, 95%): coverage=94.56% < 95%
- seed 1004 (observed, quantile, 80%): coverage=60.14% < 80%
- seed 1004 (observed, quantile, 90%): coverage=73.03% < 90%
- seed 1004 (observed, quantile, 95%): coverage=86.30% < 95%
- seed 1004 (observed, conformal_static, 80%): coverage=74.78% < 80%
- seed 1004 (observed, conformal_static, 90%): coverage=87.36% < 90%
- seed 1004 (observed, conformal_static, 95%): coverage=93.12% < 95%
- seed 1004 (observed, conformal_aci, 90%): coverage=89.86% < 90%
- seed 1004 (observed, conformal_aci, 95%): coverage=94.68% < 95%
- seed 1004 (truth, quantile, 80%): coverage=68.71% < 80%
- seed 1004 (truth, quantile, 90%): coverage=79.80% < 90%
- seed 1004 (truth, quantile, 95%): coverage=89.67% < 95%
- seed 1005 (observed, quantile, 80%): coverage=65.51% < 80%
- seed 1005 (observed, quantile, 90%): coverage=78.48% < 90%
- seed 1005 (observed, quantile, 95%): coverage=88.81% < 95%
- seed 1005 (observed, conformal_static, 80%): coverage=64.65% < 80%
- seed 1005 (observed, conformal_static, 90%): coverage=75.36% < 90%
- seed 1005 (observed, conformal_static, 95%): coverage=85.21% < 95%
- seed 1005 (observed, conformal_aci, 80%): coverage=78.34% < 80%
- seed 1005 (observed, conformal_aci, 90%): coverage=87.94% < 90%
- seed 1005 (observed, conformal_aci, 95%): coverage=93.18% < 95%
- seed 1005 (truth, quantile, 80%): coverage=68.26% < 80%
- seed 1005 (truth, quantile, 90%): coverage=78.73% < 90%
- seed 1005 (truth, quantile, 95%): coverage=87.67% < 95%
- seed 1005 (truth, conformal_static, 80%): coverage=65.88% < 80%
- seed 1005 (truth, conformal_static, 90%): coverage=76.82% < 90%
- seed 1005 (truth, conformal_static, 95%): coverage=86.92% < 95%
- seed 1005 (truth, conformal_aci, 90%): coverage=89.49% < 90%
- seed 1005 (truth, conformal_aci, 95%): coverage=93.95% < 95%

## Latency & Throughput (`seed=42`, excluding warm-up)

| Path | Measured Calls | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: | ---: |
| In-process Python (`valuate_existing_bond`) | 200 (after 20 warm-up) | 8.42 | 12.82 | 13.71 |
| HTTP ASGI (`TestClient` `POST /api/valuate`, in-process) | 200 (after 20 warm-up) | 13.21 | 17.80 | 18.97 |

- **Batch CSV Throughput (`evaluate_batch_csv`, 500 rows)**: `4.139 s` (`120.8 bonds/sec`)


## 10x Data-Scale Run (`n_bonds=1200`, `seed=42`, Profiled) — INCOMPLETE

> **INCOMPLETE RUN**: Stages 1–3 (all 5 unseen seeds `1001`–`1005`, 5-seed summary, and latency/throughput on `seed=42`) completed in ~11 minutes. Stage 4 (`n_bonds=1200` full engine build + walk-forward evaluation) was still running after ~18m55s (total suite elapsed > 1800s / 30 minutes) and was stopped per the 30-minute runtime cap.

---

**Total Benchmark Suite Elapsed**: `> 1800 s` (INCOMPLETE — stopped during 10x Data-Scale Run)

## Data-Scale Profiling (`1x / 2x / 4x`, `seed=42`, Measured Under `cProfile` + `tracemalloc` Instrumentation)

All `1x / 2x / 4x` timings in this section were **measured under `cProfile` and `tracemalloc` instrumentation** (which adds allocation-tracking and call-profiling overhead), writing results after each scale. For comparison, an **uninstrumented** `1x` (`n_bonds=120`, `seed=42`) run completed in **`93.74 s`** total (`1.42 s` generation + `92.32 s` `build_from_dataset`), versus **`152.75 s`** (`11.22 s` generation + `141.53 s` build) under `cProfile` + `tracemalloc` instrumentation.

### Scale `n_bonds=120` (1x, Instrumented with `cProfile` + `tracemalloc`)

- **Dataset Size**: `120` bonds, `6650` trades, `4176` curve rows
- **Uninstrumented Reference (`n_bonds=120`, `seed=42`)**: generation `1.42 s`, `build_from_dataset` `92.32 s`, total `93.74 s`
- **Synthetic Generation Time (instrumented, `tracemalloc` active)**: `11.22 s`
- **Engine Build + Calibration + Walk-Forward Time (instrumented, `cProfile` + `tracemalloc`)**: `141.53 s`
- **Total Stage Time (instrumented)**: `152.75 s`
- **Memory (`tracemalloc` peak)**: `35.5 MB` (after gen: `29.0 MB`)
- **Process RSS**: unavailable (Windows `psapi` handle not bound)

#### Top Functions by Self Time (`cProfile`, `build_from_dataset`)

```text
         35133990 function calls (35061309 primitive calls) in 140.823 seconds
   Ordered by: internal time
   List reduced from 1544 to 10 due to restriction <10>
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
    89904   42.962    0.000  102.238    0.001 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:193(predict_ladder)
    90824    9.547    0.000    9.547    0.000 {method 'argsort' of 'numpy.ndarray' objects}
    89904    9.159    0.000    9.355    0.000 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:135(_base_weights)
   538488    8.272    0.000    8.272    0.000 {method 'cumsum' of 'numpy.ndarray' objects}
   538488    6.495    0.000    9.862    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\_methods.py:96(_clip)
    89904    4.500    0.000  108.358    0.001 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:53(_build_ladder_features_for_query)
   122799    3.889    0.000    6.560    0.000 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:19(project_monotonic_ladder)
   804138    3.767    0.000    3.767    0.000 {method 'reduce' of 'numpy.ufunc' objects}
  1077025    2.920    0.000    2.920    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\getlimits.py:412(__init__)
   539144    2.135    0.000    6.114    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\fromnumeric.py:66(_wrapreduction)
```

#### Top Functions by Cumulative Time (`cProfile`, `build_from_dataset`)

```text
         35133990 function calls (35061309 primitive calls) in 140.823 seconds
   Ordered by: cumulative time
   List reduced from 1544 to 10 due to restriction <10>
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.165    0.165  141.523  141.523 C:\Users\acer\Desktop\TrustPrice\src\trustprice\api\service.py:129(build_from_dataset)
    89904    4.500    0.000  108.358    0.001 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:53(_build_ladder_features_for_query)
    89904   42.962    0.000  102.238    0.001 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:193(predict_ladder)
        1    0.531    0.531   91.570   91.570 C:\Users\acer\Desktop\TrustPrice\src\trustprice\uncertainty\evaluate.py:142(evaluate_uncertainty)
       19    0.546    0.029   46.368    2.440 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:237(_predict_batch_with_components)
        8    0.008    0.001   39.733    4.967 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:154(fit)
       11    0.001    0.000   36.523    3.320 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:284(predict_batch)
  1711690    1.747    0.000   32.284    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\fromnumeric.py:48(_wrapfunc)
        2    0.061    0.031   24.810   12.405 C:\Users\acer\Desktop\TrustPrice\src\trustprice\uncertainty\conformal.py:105(fit)
       11    0.483    0.044   24.679    2.244 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:105(_build_training_matrix)
```

### Scale `n_bonds=240` (2x, Instrumented with `cProfile` + `tracemalloc`)

- **Dataset Size**: `240` bonds, `14790` trades, `4176` curve rows
- **Synthetic Generation Time (instrumented, `tracemalloc` active)**: `22.28 s`
- **Engine Build + Calibration + Walk-Forward Time (instrumented, `cProfile` + `tracemalloc`)**: `425.98 s`
- **Total Stage Time (instrumented)**: `448.27 s`
- **Memory (`tracemalloc` peak)**: `65.9 MB` (after gen: `56.2 MB`)
- **Process RSS**: unavailable (Windows `psapi` handle not bound)

#### Top Functions by Self Time (`cProfile`, `build_from_dataset`)

```text
         68804915 function calls (68724637 primitive calls) in 424.763 seconds
   Ordered by: internal time
   List reduced from 1293 to 10 due to restriction <10>
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
   188561  157.859    0.001  354.987    0.002 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:193(predict_ladder)
   189349   48.995    0.000   48.995    0.000 {method 'argsort' of 'numpy.ndarray' objects}
   188561   37.225    0.000   37.753    0.000 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:135(_base_weights)
  1129638   33.048    0.000   33.048    0.000 {method 'cumsum' of 'numpy.ndarray' objects}
  1129638   14.972    0.000   23.023    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\_methods.py:96(_clip)
   188561   10.816    0.000  369.049    0.002 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:53(_build_ladder_features_for_query)
  1544734    9.686    0.000    9.686    0.000 {method 'reduce' of 'numpy.ufunc' objects}
   257458    8.738    0.000   14.796    0.000 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:19(project_monotonic_ladder)
  2259324    6.941    0.000    6.941    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\getlimits.py:412(__init__)
  1130294    5.086    0.000   15.780    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\fromnumeric.py:66(_wrapreduction)
```

#### Top Functions by Cumulative Time (`cProfile`, `build_from_dataset`)

```text
         68804915 function calls (68724637 primitive calls) in 424.763 seconds
   Ordered by: cumulative time
   List reduced from 1293 to 10 due to restriction <10>
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.348    0.348  425.958  425.958 C:\Users\acer\Desktop\TrustPrice\src\trustprice\api\service.py:129(build_from_dataset)
   188561   10.816    0.000  369.049    0.002 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:53(_build_ladder_features_for_query)
   188561  157.859    0.001  354.987    0.002 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\baseline.py:193(predict_ladder)
        1    1.240    1.240  292.713  292.713 C:\Users\acer\Desktop\TrustPrice\src\trustprice\uncertainty\evaluate.py:142(evaluate_uncertainty)
       19    1.128    0.059  142.662    7.509 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:237(_predict_batch_with_components)
  3583665    4.133    0.000  115.901    0.000 C:\Users\acer\miniconda3\envs\trustprice\Lib\site-packages\numpy\_core\fromnumeric.py:48(_wrapfunc)
       11    0.002    0.000  114.940   10.449 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:284(predict_batch)
        2    0.928    0.464  109.793   54.896 C:\Users\acer\Desktop\TrustPrice\src\trustprice\uncertainty\evaluate.py:65(_extract_feature_matrix)
        8    0.010    0.001   96.198   12.025 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:154(fit)
       11    1.089    0.099   68.026    6.184 C:\Users\acer\Desktop\TrustPrice\src\trustprice\models\ml_model.py:105(_build_training_matrix)
```

### Scale `n_bonds=480` (4x, Instrumented with `cProfile` + `tracemalloc`) — INCOMPLETE

> **INCOMPLETE SCALE RUN**: Under `cProfile` and `tracemalloc` instrumentation, `n_bonds=120` (1x, `152.75 s`) and `n_bonds=240` (2x, `448.27 s`) completed in ~10 minutes. `n_bonds=480` (4x) ran for ~20m09s (~1209 s) inside `build_from_dataset` before the 30-minute (1800 s) total profiling cap was reached and the run was stopped.

### Measured Scale Growth Summary (`1x -> 2x`, `seed=42`, Instrumented with `cProfile` + `tracemalloc`)

| Scale | n_bonds | Trades | Gen (s, instr.) | Build (s, instr.) | Total (s, instr.) | Build Ratio (`2x / 1x`) | `predict_ladder` Cumtime (s, instr.) | Peak `tracemalloc` (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1x | 120 | 6650 | 11.22 | 141.53 | 152.75 | - | 102.24 (72.2% of build) | 35.5 |
| 2x | 240 | 14790 | 22.28 | 425.98 | 448.27 | 3.01x | 354.99 (83.3% of build) | 65.9 (1.86x) |
| 4x | 480 | - | - | >1209 (stopped) | >1209 (stopped) | - | - | - |

- **Actual Measured Bottleneck**: `trustprice.models.baseline.predict_ladder` (called by `trustprice.models.ml_model._build_ladder_features_for_query`). At 1x (instrumented) it accounts for `102.24 s` (`72.2%` of `build_from_dataset`), and at 2x (instrumented) it grows `3.47x` to `354.99 s` (`83.3%` of `build_from_dataset`), with NumPy `argsort`, `_base_weights`, `cumsum`, and `_clip` dominating self time.
- **Measured Growth Rate (`1x -> 2x`, under `cProfile` + `tracemalloc`)**:
  - Generation time: `1.99x` (`T_gen ~ n_bonds^0.99`, linear).
  - Total build time (`build_from_dataset`): `3.01x` (`T_build ~ n_bonds^1.59`, superlinear).
  - Bottleneck (`predict_ladder` cumtime): `3.47x` (`T_ladder ~ n_bonds^1.80`, approaching quadratic $O(N_{\text{queries}} \times N_{\text{window}})$ because doubling `n_bonds` doubles both query count and rolling comparable-window trade count).
  - Peak `tracemalloc` memory: `1.86x` (`~n_bonds^0.89`, near-linear; OS process RSS was unavailable on Windows due to `psapi` handle binding).

### 10x (`n_bonds=1200`) Two-Point Extrapolation & Observed Run Record

- **Real 10x Run Status**: Stopped after running for ~18m55s (~1135 s) inside `build_from_dataset` when the full benchmark suite hit its 30-minute (1800 s) cap.
- **Extrapolation Method**: Two-point power-law extrapolation $T(n) = T(120) \cdot (n / 120)^b$ from the two completed instrumented points (`1x` at `n=120` and `2x` at `n=240`, where $b = \log_2(T(240)/T(120))$). All 10x figures below are **two-point extrapolations from instrumented runs, NOT measured**:
  - **Extrapolated 4x Build Time (sanity check, NOT measured)**: `1282.1 s` (`21.4 min`) — consistent with the real 4x instrumented run still running past `1209 s` (`20m09s`).
  - **Extrapolated 10x Generation Time (two-point extrapolation, NOT measured)**: `109.6 s` (`b = 0.99`).
  - **Extrapolated 10x Build Time (two-point extrapolation, NOT measured)**: `5502.1 s` (`91.7 min`, `b = 1.59`; if `predict_ladder` dominates at `b = 1.80`, `102.24 * 10^1.80 = 6451 s` / `107.5 min`).
  - **Extrapolated 10x `tracemalloc` Peak Memory (two-point extrapolation, NOT measured)**: `~277.1 MB` (`b = 0.89`).

### Remediation Design for the Measured Bottleneck (UNTESTED)

> **Status**: Untested design proposal only (no model or baseline code was modified in Step 9).

1. **Vectorize / Pre-index `TradeHistoryIndex` + `predict_ladder` Across the 6-Rung Rating Ladder**:
   - Currently `predict_ladder` recomputes `_base_weights` and `np.argsort` inside a Python loop over all 6 ratings for each query, AND `_build_ladder_features_for_query` is called repeatedly from `fit()`, `predict_batch()`, `SigmaEstimator.fit()`, and `evaluate_uncertainty()`.
   - **Design**:
     1. Compute `_base_weights` **once per query** (since recency, tenor, sector, issuer, and bond-type weights do not depend on the target rating rung; only `rating_diff` changes across the 6 rungs).
     2. Vectorize the 6-rung rating-adjusted spreads and weighted median across `(6, n_window)` in a single NumPy pass (or pre-sort `observed_spread_bps` once per window / bucket by `(sector, rating)`).
     3. **Share/cache ladder features across pipeline stages**: `TrustPriceEngine.build_from_dataset` currently builds `build_from_dataset` features separately in `MonotonicSpreadModel.fit()` (including tuning + OOF), `SigmaEstimator.fit()`, and `evaluate_uncertainty()`. Computing the `(N, 6, F)` feature tensor once per `(train, cal, test)` split and slicing it across tuning, OOF sigma, and conformal calibration eliminates ~3–5x redundant `predict_ladder` evaluations without changing any numerical output.
