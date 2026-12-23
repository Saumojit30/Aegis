# evaluation Specification

## Purpose
Specifies multi-horizon trajectory error metrics, peak metrics, and patient-level bootstrap confidence intervals for validating forecasts.

## Requirements

### Requirement: Multi-Horizon Trajectory Metrics
The evaluation module MUST calculate Mean Absolute Error (MAE) and Root Mean Squared Error (RMSE) across primary (0–120 min), delayed (120–180 min), and full (0–180 min) horizons.

#### Scenario: Calculating trajectory metrics
- **WHEN** predicted and ground truth trajectories are evaluated
- **THEN** separate MAE and RMSE values MUST be computed for steps 1..24, steps 25..36, and steps 1..36
- **AND** invalid/masked points MUST be excluded from error aggregation.

### Requirement: Patient-Level Bootstrap Confidence Intervals
The evaluation module MUST compute paired bootstrap confidence intervals (95% CI) resampled at the patient level rather than sample level.

#### Scenario: Generating confidence intervals
- **WHEN** evaluating metrics across a cohort of held-out test patients
- **THEN** bootstrap resampling MUST draw whole patients with replacement
- **AND** return empirical 2.5th and 97.5th percentiles.

## Requirements

### Requirement: Patient-Level Splits
Train, validation, calibration, and test sets MUST be disjoint at the
patient level and stratified by glycaemic group. The split MUST be fixed
and recorded before training. Test patients MUST NOT influence training,
early stopping, model selection, or thresholds.

#### Scenario: Overlapping patient
- **WHEN** a patient ID appears in two splits
- **THEN** the run MUST fail before training starts.

### Requirement: Same-Run Comparison
Baselines and candidates MUST be fitted on the same train patients and
scored on the same test meals in one run. No number may be copied from a
previous run or written by hand into a report.

#### Scenario: Report generation
- **WHEN** report tables are generated
- **THEN** every value MUST come from the run's results JSON.

### Requirement: Honest Conformal Coverage
Conformal quantiles MUST be fitted on calibration patients only and
coverage MUST be reported on test patients together with mean interval
width.

#### Scenario: Coverage reporting
- **WHEN** coverage is reported for a scenario
- **THEN** interval width MUST be reported beside it.

### Requirement: Personalisation Scoring
Adaptation meals MUST be excluded from scoring, and the scored meal set
MUST be identical for every K so the K-curve is comparable.

#### Scenario: K-curve
- **WHEN** K increases from 0 to 5
- **THEN** only the adaptation set changes, never the scored set.
