# Aegis Project Status

Last updated: 2026-12-23

## Current state

Research prototype. The architecture and code are built, and the real
CGMacros data is ingested locally; **training and evaluation on it have
not been done yet**. The demo still runs on the synthetic dataset in
`data/demo/` (6 invented patients, 54 meals).

## Done

- Data pipeline: 5-min resampling, missingness masks, meal/static/anchor
  features, synthetic EHR generator (flagged `is_synthetic: true`).
- Models: Candidate S (GRU + dual-gamma head), Candidate U (unstructured),
  baselines B0-B4, few-shot PCA-Ridge personalisation, similarity prior.
- Uncertainty/degradation machinery: conformal interval code, scenarios
  D0-D7, reliability rules.
- Serving: FastAPI backend + inference service, typed contracts, replay,
  SQLite/Postgres models, Dockerfiles and compose file.
- Dashboard UI (illustrative; not yet wired to live inference).
- CGMacros ingestion: checksum-verified download, harmonisation across
  9 header variants, audit in `reports/cgmacros_audit.md` (45 participants
  15/16/14 by group, 1,706 meals, 1,260 isolated-meal samples at 80%
  Dexcom coverage). Raw/processed data gitignored.
- 101 test functions; CI runs ruff + pytest on Python 3.11/3.12.

## Not done / known gaps

- No model has been trained or evaluated on the real CGMacros data yet.
- No validated performance, coverage, or latency numbers. Earlier figures
  were withdrawn in Dec 2026 (synthetic-demo metrics, hardcoded report
  rows, in-sample conformal coverage). See README "Evaluation status".
- Insulin/walk/sequencing effects are unvalidated assumptions.
- No API authentication or rate limiting; permissive CORS.
- Meal preset values not re-verified against IFCT/USDA sources.

## Next

1. Patient-level train/validate/calibrate/test evaluation per the README
   protocol; publish results whatever they are.
2. Wire dashboard to live inference; remove duplicate static UI.
3. Auth, rate limits, measured latency before any deployment claim.
