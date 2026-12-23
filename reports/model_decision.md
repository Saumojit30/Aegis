# Model decision

Generated 2026-12-23 by `python scripts/evaluate_cgmacros.py` from `reports/results_cgmacros.json` (code at `3fb9b88`, data archive sha256 `05c8b0e6f1a2...`, split seed 42, neural seeds [42, 43, 44]).

Before running, I set the criterion: Candidate S beats B1 (population mean) and B2 (Ridge) on test MAE 0-120 as a point estimate, with the paired patient-bootstrap interval reported either way.

- Candidate S MAE 0-120: **24.26 mg/dL**
- B1: 27.87 mg/dL (S - B1 = -3.60, 95% CI [-6.39, -1.19])
- B2: 25.27 mg/dL (S - B2 = -1.01, 95% CI [-2.69, 0.98])
- Criterion **met**.

## Personalisation K-curve

Adaptation uses each test patient's chronologically first K meals; those meals are excluded from scoring and the scored set is identical for every K. The PCA basis and similarity prior come from train patients only.

| K | MAE 0-120 [95% CI] | MAE 120-180 | Peak error |
|---|---|---|---|
| 0 | 24.92 [17.56, 31.15] | 25.68 | 39.07 |
| 1 | 25.64 [18.77, 31.61] | 27.03 | 33.93 |
| 3 | 24.61 [17.44, 31.02] | 25.75 | 31.96 |
| 5 | 23.55 [16.71, 29.26] | 25.97 | 30.82 |

Adapted (K=5) minus unadapted S: -0.71 mg/dL [-2.56, 0.69]. K=5 minus K=0: -1.37 [-2.93, -0.39].
