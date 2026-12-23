# evaluation Specification (delta)

## Purpose
How I evaluate Aegis on real CGMacros patients: fixed patient-level splits,
baselines and candidates compared in one run, calibration kept disjoint
from test, and every published number generated from a single results file.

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
