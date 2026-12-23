# Degradation scenarios D0-D7 on held-out patients

Generated 2026-12-23 by `python scripts/evaluate_cgmacros.py` from `reports/results_cgmacros.json` (code at `3fb9b88`, data archive sha256 `05c8b0e6f1a2...`, split seed 42, neural seeds [42, 43, 44]).

Each scenario transforms calibration and test inputs the same way; conformal quantiles are recalibrated on calibration patients only and coverage is measured on test. D6 is cold start (similarity-prior adaptation, zero past meals); D7 clamps predictions to 40-400 mg/dL.

| Scenario | MAE 0-120 [95% CI] | MAE 0-180 | Peak error | 90% coverage | Mean width |
|---|---|---|---|---|---|
| D0 | 24.26 [16.93, 30.40] | 24.96 | 37.11 | 96.2% | 146.1 mg/dL |
| D1_15m | 24.10 [16.96, 30.11] | 24.67 | 37.09 | 96.6% | 149.2 mg/dL |
| D1_30m | 24.05 [17.19, 29.73] | 24.70 | 36.49 | 97.0% | 152.0 mg/dL |
| D1_60m | 26.46 [20.08, 31.82] | 27.99 | 36.73 | 95.8% | 157.3 mg/dL |
| D2_20 | 24.24 [16.86, 30.40] | 24.81 | 37.20 | 96.6% | 148.9 mg/dL |
| D2_50 | 24.10 [16.83, 30.17] | 24.61 | 36.96 | 96.4% | 147.6 mg/dL |
| D3 | 25.16 [17.47, 31.83] | 25.29 | 42.43 | 96.0% | 156.2 mg/dL |
| D4 | 26.46 [20.08, 31.82] | 27.99 | 36.73 | 95.8% | 157.3 mg/dL |
| D5 | 25.77 [18.74, 32.03] | 26.52 | 36.22 | 96.4% | 152.0 mg/dL |
| D6 | 24.92 [17.56, 31.15] | 25.17 | 39.07 | 96.8% | 155.8 mg/dL |
| D7 | 24.26 [16.93, 30.40] | 24.96 | 37.11 | 96.2% | 146.1 mg/dL |
