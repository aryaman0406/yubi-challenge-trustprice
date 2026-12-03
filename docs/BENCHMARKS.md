
=== SEED 42 (total=17.44s, train=5.10s, obs_inf=1.08s, truth_inf=8.92s, failed_solver=0) ===
Isotonic changed rate: ML_obs=0.031, ML_truth=0.018, Base_truth=0.000
--- Observed Test Trade Spreads (bps) ---
      group    model    n   mae  medae  rmse   bias
    overall baseline 1648 40.63  27.90 56.11 -15.21
    overall       ml 1648 34.40  18.19 54.12 -12.69
     liquid baseline 1186 35.66  27.11 47.28  -7.35
     liquid       ml 1186 27.76  15.54 42.36  -5.52
semi_liquid baseline  406 50.48  29.49 69.91 -31.71
semi_liquid       ml  406 48.76  27.07 72.84 -27.91
   illiquid baseline   56 74.53  52.45 99.32 -61.97
   illiquid       ml   56 70.87  46.37 98.61 -54.11
 cold_start baseline  223 34.05  24.25 49.62 -14.38
 cold_start       ml  223 26.66  14.67 43.29  -6.34
     normal baseline 1045 26.22  18.31 36.97  12.12
     normal       ml 1045 21.05  11.68 33.35   9.44
     stress baseline  603 65.61  57.72 78.96 -62.57
     stress       ml  603 57.54  41.98 77.96 -51.04
--- Hidden Evaluation Truth (All Active Test Bond-Days, bps) ---
       group    model     n   mae  medae   rmse   bias
     overall baseline 13561 51.18  34.87  70.61 -35.50
     overall       ml 13561 44.55  25.53  67.42 -28.31
      liquid baseline  3405 33.52  25.52  43.56  -6.71
      liquid       ml  3405 25.62  14.36  38.13  -4.86
 semi_liquid baseline  5493 46.35  30.08  63.47 -29.25
 semi_liquid       ml  5493 43.08  25.80  63.53 -24.67
    illiquid baseline  4663 69.78  47.64  91.48 -63.89
    illiquid       ml  4663 60.11  35.50  86.04 -49.72
never_traded baseline  1464 56.13  40.75  74.83 -39.09
never_traded       ml  1464 53.26  35.50  74.44 -35.47
  cold_start baseline  2148 56.52  38.56  77.46 -47.27
  cold_start       ml  2148 47.48  28.71  70.75 -34.52
      normal baseline  8708 26.03  20.92  33.28  -1.84
      normal       ml  8708 20.79  14.84  28.14   3.62
      stress baseline  4853 96.32  90.78 109.29 -95.91
      stress       ml  4853 87.18  76.02 106.20 -85.59
ML MAE losses vs Baseline: None

=== SEED 101 (total=17.54s, train=4.90s, obs_inf=1.50s, truth_inf=9.61s, failed_solver=0) ===
Isotonic changed rate: ML_obs=0.018, ML_truth=0.010, Base_truth=0.000
--- Observed Overall ---
  group    model    n   mae  medae  rmse  bias
overall baseline 2034 19.63  14.02 29.64  1.02
overall       ml 2034 17.64  11.67 27.89  3.60
--- Truth Overall ---
  group    model     n   mae  medae  rmse   bias
overall baseline 13128 23.98  18.00 31.97 -14.69
overall       ml 13128 16.96  12.77 23.00  -0.53
ML MAE losses vs Baseline: ['observed/cold_start: ML MAE 22.93 > Baseline 22.81']

=== SEED 202 (total=15.22s, train=4.40s, obs_inf=1.26s, truth_inf=8.11s, failed_solver=0) ===
Isotonic changed rate: ML_obs=0.000, ML_truth=0.000, Base_truth=0.000
--- Observed Overall ---
  group    model    n  mae  medae  rmse   bias
overall baseline 1828 22.4  16.50 33.36  -7.93
overall       ml 1828 21.0  13.84 33.07 -11.92
--- Truth Overall ---
  group    model     n   mae  medae  rmse   bias
overall baseline 11787 27.96  21.36 36.59 -20.71
overall       ml 11787 24.92  17.25 34.16 -19.59
ML MAE losses vs Baseline: ['observed/stress: ML MAE 29.54 > Baseline 27.82', 'truth/never_traded: ML MAE 39.43 > Baseline 36.32']

=== SEED 303 (total=21.86s, train=6.44s, obs_inf=2.35s, truth_inf=11.25s, failed_solver=0) ===
Isotonic changed rate: ML_obs=0.087, ML_truth=0.069, Base_truth=0.000
--- Observed Overall ---
  group    model    n   mae  medae  rmse   bias
overall baseline 2308 41.25  28.36 56.94 -16.78
overall       ml 2308 33.62  18.72 50.96 -16.35
--- Truth Overall ---
  group    model     n   mae  medae  rmse   bias
overall baseline 13138 47.85  31.54 67.49 -32.08
overall       ml 13138 40.91  23.32 62.06 -27.76
ML MAE losses vs Baseline: None

Total 4-seed benchmark time: 72.08s
