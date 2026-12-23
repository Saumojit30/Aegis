# Baselines on held-out CGMacros patients

Generated 2026-12-23 by `python scripts/evaluate_cgmacros.py` from `reports/results_cgmacros.json` (code at `3fb9b88`, data archive sha256 `05c8b0e6f1a2...`, split seed 42, neural seeds [42, 43, 44]).

I split the 45 participants by patient, stratified by glycaemic group: 27 train / 6 validation / 6 calibration / 6 test (`configs/cgmacros_splits.json`, fixed before training). 19 meals were excluded by my explicit macro outlier bounds and counted in the results JSON. Test scoring uses 155 meals from 6 unseen patients, after each test patient's first 5 meals are set aside for personalisation. MAE is the mean of per-patient means; intervals are patient-level bootstrap 95% CIs (1,000 resamples). With 6 test patients these intervals are wide, and per-group numbers (2 patients each) are descriptive only.

| Model | MAE 0-120 [95% CI] | MAE 120-180 | Peak error | Time-to-peak err | Clarke A | Clarke A+B |
|---|---|---|---|---|---|---|
| B0 persistence | 33.16 [22.01, 42.08] | 30.18 | 62.53 | 77.9 min | 60.6% | 96.7% |
| B1 population mean | 27.87 [22.86, 32.87] | 29.51 | 39.66 | 39.7 min | 60.6% | 98.6% |
| B2 Ridge | 25.27 [18.95, 30.98] | 27.49 | 34.34 | 41.7 min | 66.1% | 97.6% |
| B3 HistGradientBoosting | 24.12 [17.31, 30.22] | 28.00 | 30.93 | 43.3 min | 67.5% | 97.9% |
| B4 patient mean (population fallback for unseen patients) | 28.29 [22.32, 33.77] | 29.91 | 40.77 | 45.3 min | 60.0% | 97.9% |

All baselines were fitted on the 27 train patients only. B4 (patient mean) therefore falls back to the train population mean for unseen test patients; the personalised comparison is Adapted S in `ablations.md`.
