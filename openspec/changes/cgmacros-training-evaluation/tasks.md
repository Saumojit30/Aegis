# Tasks: Training and Evaluation on CGMacros

## Splits
- [x] Stratified patient split 27/6/6/6, fixed seed, committed to `configs/cgmacros_splits.json`
- [x] Macro outlier bounds in code; excluded meals counted

## Training
- [x] Baselines B0-B4 fitted on train patients
- [x] Candidate U and S, 3 seeds, early stopping on validation
- [x] Personalisation basis + similarity prior from train patients only

## Evaluation
- [x] Test scoring: MAE 0-120/120-180, peak, time-to-peak, Clarke zones, per group
- [x] Adapted S K-curve with adaptation meals excluded from scoring
- [x] Conformal intervals from calibration patients; coverage + width on test
- [x] Degradation D0-D7 on test, recalibrated on calibration only
- [x] Patient-level bootstrap intervals and paired differences

## Reporting
- [x] Single results JSON with provenance (data checksum, splits, seeds, commit)
- [x] Regenerate report tables from the JSON
- [x] README results section from the same JSON, intervals included
- [x] One command reproduces the full run

## Tests
- [x] Split disjointness and stratification test
- [x] Adaptation-exclusion test (scored meals identical across K)
- [x] Calibration/test disjointness asserted in code
- [x] Ruff clean, CI green
