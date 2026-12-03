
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

# Refusal Evaluation (4 Seeds: 42, 101, 202, 303)
Command: `PYTHONPATH=src python -m trustprice.bench_refusal`

=== REFUSAL SEED 42 ===
       period    n  refused_n  refusal_rate  all_mae  accepted_mae  refused_mae  random_accepted_mae  error_reduction_vs_random  accepted_cov90  refused_cov90  accepted_width90
      overall 1648        918        0.5570    34.40         17.00        48.24                34.67                      17.67          0.8370         0.8627             65.15
before_stress  411         83        0.2019    16.22         13.68        26.26                16.30                       2.61          0.8933         0.9036             59.62
during_stress  603        547        0.9071    57.54         34.78        59.87                56.59                      21.81          0.5893         0.8391             86.60
 after_stress  634        288        0.4543    24.17         17.27        32.46                24.10                       6.82          0.8237         0.8958             66.91
--- Refusal Curve (seed=42) ---
 refusal_rate  accepted_n  accepted_mae  accepted_cov90  accepted_width90
       0.0000        1648         34.40          0.8513            221.18
       0.0498        1566         31.11          0.8436            168.47
       0.1001        1483         29.53          0.8348            142.61
       0.2002        1318         26.66          0.8194            107.78
       0.2998        1154         24.51          0.8024             85.98
       0.3999         989         22.07          0.7958             72.27
       0.5000         824         19.20          0.7985             62.07

=== REFUSAL SEED 101 ===
       period    n  refused_n  refusal_rate  all_mae  accepted_mae  refused_mae  random_accepted_mae  error_reduction_vs_random  accepted_cov90  refused_cov90  accepted_width90
      overall 2034        323        0.1588    17.64         15.90        26.85                17.68                       1.78          0.8849         0.9536             64.59
before_stress  515         47        0.0913    14.41         13.55        22.98                14.48                       0.92          0.9060         0.9362             64.33
during_stress  717        173        0.2413    22.73         20.35        30.21                22.64                       2.30          0.8456         0.9595             70.50
 after_stress  802        103        0.1284    15.16         14.01        22.97                15.24                       1.23          0.9013         0.9515             60.17

=== REFUSAL SEED 202 ===
       period    n  refused_n  refusal_rate  all_mae  accepted_mae  refused_mae  random_accepted_mae  error_reduction_vs_random  accepted_cov90  refused_cov90  accepted_width90
      overall 1828       1053        0.5760    21.00         16.25        24.49                20.81                       4.56          0.8503         0.8851             50.00
before_stress  464        126        0.2716    14.95         13.65        18.41                14.94                       1.28          0.8964         0.9365             47.63
during_stress  638        481        0.7539    29.54         26.27        30.61                28.52                       2.25          0.6879         0.8482             55.52
 after_stress  726        446        0.6143    17.36         13.78        19.61                17.33                       3.56          0.8857         0.9103             49.76

=== REFUSAL SEED 303 ===
       period    n  refused_n  refusal_rate  all_mae  accepted_mae  refused_mae  random_accepted_mae  error_reduction_vs_random  accepted_cov90  refused_cov90  accepted_width90
      overall 2308       1356        0.5875    33.62         16.73        45.47                33.45                      16.72          0.8634         0.9100             59.41
before_stress  573         89        0.1553    13.67         12.85        18.10                13.69                       0.83          0.8967         0.9438             46.82
during_stress  800        718        0.8975    59.88         37.33        62.46                60.40                      23.07          0.5244         0.9136             78.99
 after_stress  935        549        0.5872    23.37         17.21        27.70                23.77                       6.56          0.8938         0.8998             71.03
