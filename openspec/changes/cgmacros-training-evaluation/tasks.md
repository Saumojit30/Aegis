# Tasks: Training and Evaluation on CGMacros

## Splits
- [ ] Stratified patient split 27/6/6/6, fixed seed, committed to `configs/cgmacros_splits.json`
- [ ] Macro outlier bounds in code; excluded meals counted

## Training
- [ ] Baselines B0-B4 fitted on train patients
- [ ] Candidate U and S, 3 seeds, early stopping on validation
- [ ] Personalisation basis + similarity prior from train patients only

## Evaluation
- [ ] Test scoring: MAE 0-120/120-180, peak, time-to-peak, Clarke zones, per group
- [ ] Adapted S K-curve with adaptation meals excluded from scoring
- [ ] Conformal intervals from calibration patients; coverage + width on test
- [ ] Degradation D0-D7 on test, recalibrated on calibration only
- [ ] Patient-level bootstrap intervals and paired differences

## Reporting
- [ ] Single results JSON with provenance (data checksum, splits, seeds, commit)
- [ ] Regenerate report tables from the JSON
- [ ] README results section from the same JSON, intervals included
- [ ] One command reproduces the full run

## Tests
- [ ] Split disjointness and stratification test
- [ ] Adaptation-exclusion test (scored meals identical across K)
- [ ] Calibration/test disjointness asserted in code
- [ ] Ruff clean, CI green
