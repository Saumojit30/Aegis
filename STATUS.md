# Aegis Project Status

Last updated: 2026-12-23

## Current state

Research prototype. The architecture and code are built, CGMacros is
ingested, I've run the first training/evaluation on real held-out
patients (results in `reports/results_cgmacros.json`), and the dashboard
now shows live predictions from that model for synthetic demo patient
profiles. The synthetic dataset in `data/demo/` (6 invented patients,
54 meals) remains for offline pipeline/tests.

## Done

- Data pipeline: 5-min resampling, missingness masks, meal/static/anchor
  features, synthetic EHR generator (flagged `is_synthetic: true`).
- Models: Candidate S (GRU + dual-gamma head), Candidate U (unstructured),
  baselines B0-B4, few-shot PCA-Ridge personalisation, similarity prior.
- Uncertainty/degradation machinery: conformal interval code, scenarios
  D0-D7, reliability rules.
- Serving: FastAPI backend + inference service, typed contracts, replay,
  SQLite/Postgres models, Dockerfiles and compose file.
- Dashboard wired to the live API (`NEXT_PUBLIC_API_BASE_URL`): curves,
  intervals, reliability, and what-if results from `/predict`/`/simulate`,
  explicit API-unreachable state with no example-curve fallback, served-model
  provenance in the footer. Serving bundle is the CGMacros train-split
  3-seed ensemble (`scripts/export_cgmacros_bundle.py`, gitignored);
  `/health` flags mock fallback and training data. Duplicate static
  dashboard retired to an offline shell page.
- CGMacros ingestion: checksum-verified download, harmonisation across
  9 header variants, audit in `reports/cgmacros_audit.md` (45 participants
  15/16/14 by group, 1,706 meals, 1,260 isolated-meal samples at 80%
  Dexcom coverage). Raw/processed data gitignored.
- CGMacros training/evaluation: fixed stratified patient split
  27/6/6/6 (`configs/cgmacros_splits.json`), baselines B0-B4, Candidate
  U/S (3 seeds), Adapted S K-curve, conformal coverage+width, degradation
  D0-D7 — one command (`scripts/evaluate_cgmacros.py`), results JSON is
  the single source for reports/README numbers.
- 113 test functions; CI runs ruff + pytest on Python 3.11/3.12.

## Not done / known gaps

- First real-data results rest on 6 test patients: intervals are wide,
  B3 is comparable to Candidate S, and conformal bands over-cover with
  large width. No latency numbers; no clinical validation.
- Insulin/walk/sequencing effects are unvalidated assumptions.
- No API authentication or rate limiting; permissive CORS.
- Meal preset values not re-verified against IFCT/USDA sources.

## Next

1. Larger/repeated evaluation design (more test patients per estimate)
   before drawing conclusions about the structured head.
2. Pick an API host so the public dashboard shows live curves; until then
   it shows the honest API-unreachable state.
3. Auth, rate limits, measured latency before any deployment claim.
