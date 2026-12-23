# Design Notes: Training and Evaluation

## Split construction

Stratified by HbA1c group with a fixed seed; patient IDs per split written
to `configs/cgmacros_splits.json` and committed (IDs are public in the
dataset; no measurements are included). 27/6/6/6 keeps ~750 meals for
training and ~170 each for validation, calibration, and test, with every
group present in every split.

## Leakage rules I enforce in code

- Scalers, PCA residual basis, similarity prior, and baselines fit on train
  patients only. Personalisation basis never sees calibration/test residuals.
- Early stopping and any model selection on validation patients only.
- Conformal quantiles and reliability thresholds from calibration patients
  only; coverage and width measured on test.
- Adaptation meals for a test patient are the chronologically first K and
  are removed from that patient's scored set for every K, so K-curves
  compare on identical meals.
- Features use nothing after t0; meal macros and scenario inputs are the
  only future-side information, as designed.

## Training

Candidate U and S share the encoder, features, loss, and training loop;
only the head differs, so the comparison isolates the structured-head idea.
3 seeds each, early stopping on validation MAE. Baselines are deterministic
given the split. Runtime target: full comparison on CPU in minutes, so I
can rerun it end to end instead of trusting saved outputs.

## Metrics and intervals

Per-meal errors first, then aggregated. Patient-level bootstrap (1,000
resamples of test patients with replacement) for MAE intervals and for
paired differences (S minus B1, S minus B2, Adapted minus S). Per-group
numbers are descriptive — 2 test patients per group can't support strong
claims, and the report says so.

## Outputs

- `reports/results_cgmacros.json` — every number, with provenance.
- `reports/ablations.md`, `baselines_summary.md`, `model_decision.md`,
  `uncertainty_coverage.md`, `degradation_summary.md` — regenerated from
  the JSON, replacing the withdrawal notices.
- README results section generated from the same JSON.
