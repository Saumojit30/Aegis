# Conformal coverage on held-out patients

Generated 2026-12-23 by `python scripts/evaluate_cgmacros.py` from `reports/results_cgmacros.json` (code at `3fb9b88`, data archive sha256 `05c8b0e6f1a2...`, split seed 42, neural seeds [42, 43, 44]).

I fit horizon-wise split-conformal quantiles on the 6 calibration patients (154 meals) and measure coverage on the 6 disjoint test patients. Coverage is reported with mean interval width, because coverage alone can be bought with wide bands.

| Nominal | Coverage 0-180 | Coverage 0-120 | Coverage 120-180 | Mean width |
|---|---|---|---|---|
| 90% | 96.2% | 95.2% | 98.2% | 146.1 mg/dL |
| 80% | 90.0% | 87.3% | 95.6% | 110.8 mg/dL |

This is marginal coverage over meals from 6 test patients, not a per-patient guarantee.
