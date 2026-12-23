# Aegis Project Status

Last updated: 2026-12-23

## Current state

Research prototype. The architecture and code are built; **real-data
validation has not been done**. Everything currently runs on the synthetic
demo dataset in `data/demo/` (6 invented patients, 54 meals).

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
- 95 test functions; CI runs ruff + pytest on Python 3.11/3.12.

## Not done / known gaps

- CGMacros ingestion: download helper only prints the command; no real
  data has been loaded, trained on, or evaluated against.
- No validated performance, coverage, or latency numbers. Earlier figures
  were withdrawn in Dec 2026 (synthetic-demo metrics, hardcoded report
  rows, in-sample conformal coverage). See README "Evaluation status".
- Insulin/walk/sequencing effects are unvalidated assumptions.
- No API authentication or rate limiting; permissive CORS.
- Meal preset values not re-verified against IFCT/USDA sources.

## Next

1. Real CGMacros ingestion with checksums and a loader for the released
   file layout.
2. Patient-level train/validate/calibrate/test evaluation per the README
   protocol; publish results whatever they are.
3. Wire dashboard to live inference; remove duplicate static UI.
4. Auth, rate limits, measured latency before any deployment claim.
