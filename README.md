# Aegis

**A research prototype for forecasting the 180-minute glucose curve after a meal — built to test whether physiological structure, few-shot personalisation, and calibrated uncertainty help when clinical data is scarce.**

[![CI](https://github.com/Saumojit30/Aegis/actions/workflows/ci.yml/badge.svg)](https://github.com/Saumojit30/Aegis/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

> [!WARNING]
> **Status: prototype, not validated, not a medical device.**
> The dashboard shows live predictions from the model I trained on real CGMacros patients (see [Evaluation status](#evaluation-status)), for synthetic demo patient profiles — no real participant data is served. The small synthetic dataset in `data/demo/` still exists so the pipeline and tests run offline. Those first results come from 6 test patients, so I report them with wide intervals and treat them as a starting point, not validation. Nothing here is medical advice or suitable for treatment decisions, and the insulin simulation is an unvalidated modelling assumption, not a dosing tool.

## The idea

Postprandial glucose forecasting is a small-data problem: few patients, noisy sensors, and large differences between people eating the same meal. An unconstrained neural network trained on such data tends to overfit and produce physiologically implausible curves. Aegis explores four responses to that:

1. **Structured output head** — a GRU fusion encoder (recent CGM/HR/activity, meal macros, static profile) predicts parameters of a dual-gamma absorption curve (fast carbohydrate pool + fat-delayed slow pool) instead of 36 free outputs. A small residual head is kept, L2-penalised, for what the curve family cannot express.
2. **Few-shot personalisation** — per-patient correction is a closed-form Ridge fit in a 3-component PCA residual basis, shrunk toward a prior from clinically similar patients, so a new patient adapts from a handful of observed meals without retraining the network.
3. **Uncertainty with a reliability label** — horizon-wise conformal-style intervals (nominal 90%) plus a rules engine that downgrades reliability under sensor dropout, missing wearables, cold start, or out-of-support meals.
4. **Labelled what-if simulation** — scenario modifiers are explicitly tagged `model_driven` or `assumption_driven` (e.g. post-meal walk, food sequencing, insulin pharmacokinetics), because a simulation is not a treatment effect.

## How it fits together

```mermaid
flowchart LR
    A["Meal + 60 min telemetry<br/>+ static profile"] --> B["Feature extraction<br/>(masks for missing sensors)"]
    B --> C["GRU fusion encoder"]
    C --> D["Dual-gamma kinetic head<br/>+ penalised residual"]
    D --> E["Few-shot personalisation<br/>PCA residual + Ridge"]
    E --> F["Conformal intervals<br/>+ reliability label"]
    F --> G["FastAPI service<br/>/predict · /simulate · replay"]
```

## What's actually implemented

| Component | State |
|---|---|
| Feature pipeline (5-min grid, missingness masks, meal/static/anchor features) | Implemented; exercised on the synthetic demo data and on real CGMacros meals |
| Candidate S structured forecaster + Candidate U unstructured baseline | Implemented in PyTorch (`aegis/models/`); the dashboard serves the 3-seed Candidate S ensemble trained on the CGMacros train split |
| Baselines B0–B4 (persistence, population mean, Ridge, HistGBDT, patient mean) | Implemented (`aegis/models/baselines.py`) |
| Few-shot personalisation (PCA basis, Ridge, similarity prior) | Implemented (`aegis/personalisation/`) |
| Conformal interval machinery + degradation scenarios D0–D7 | Implemented (`aegis/uncertainty/`, `aegis/degradation/`); calibrated on disjoint CGMacros patients, coverage reported with width |
| Insulin pharmacokinetics (bolus/basal, IOB) | Assumption-driven simulation only; **no insulin data in training, not validated** |
| FastAPI backend + inference service, typed contracts, replay over WebSocket, SQLite/Postgres models | Implemented (`services/`); no authentication yet — do not expose publicly with real data |
| Dashboard (Next.js) | Wired to the live API: curves, intervals, reliability, and what-if results come from `/predict` and `/simulate`; if the API is unreachable the page says so instead of showing an example curve. The hosted page shows that unreachable state until I pick an API host |
| Tests | 113 test functions across 19 modules; CI runs ruff + pytest on Python 3.11/3.12 |
| Real-data training/evaluation | Done on CGMacros (27 train / 6 validation / 6 calibration / 6 test patients); results below |

## Data

- **Demo data (`data/demo/`) is fully synthetic.** `scripts/build_demo_data.py` invents 6 patients (2 healthy, 2 prediabetes, 2 type 2 diabetes), 3 fixed meals per day for 3 days (54 meals), and generates glucose responses from a gamma curve. It exists so the pipeline, API, and tests run offline. Any metric computed on it measures recovery of the generator, not clinical performance.
- **Real dataset: CGMacros** (PhysioNet, DOI [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658)) — 45 participants (15 healthy, 16 prediabetes, 14 type 2 diabetes) over ~10 days with dual CGM, activity, and logged meal macronutrients, under CC BY-NC-SA 4.0. I ingest and evaluate on it locally: `scripts/ingest_cgmacros.py` downloads the archive, verifies it against the published SHA256SUMS, harmonises the released file layout, and builds isolated-meal samples (1,260 at 80% Dexcom coverage) under `data/processed/`. The audit in [reports/cgmacros_audit.md](reports/cgmacros_audit.md) reconciles the cohort and meal counts against the dataset paper. No CGMacros records are committed to this repo. `scripts/evaluate_cgmacros.py` trains and evaluates on the ingested samples in one run and writes `reports/results_cgmacros.json`.
- **Synthetic EHR layer** (`aegis/data/ehr_synthetic.py`) generates deterministic, explicitly flagged (`is_synthetic: true`) clinical records to exercise the multimodal plumbing. It is not patient data.
- **Meal presets** in the backend are source-labelled (IFCT 2017 / USDA) example values that have not been independently re-verified against those tables.

See [ATTRIBUTION.md](ATTRIBUTION.md) for provenance and licensing.

## Evaluation status

I evaluate on real CGMacros patients, with the split fixed before training: train/validate/calibrate/test **by patient**, stratified by glycaemic group (`configs/cgmacros_splits.json`), calibration patients disjoint from test patients, isolated meals only, adaptation meals excluded from personalisation scoring, and every baseline computed in the same run. Earlier synthetic-demo metrics were withdrawn in Dec 2026; the numbers below are the first ones from real held-out patients, generated from `reports/results_cgmacros.json` so the README can't drift from the run.

Reading them honestly: Candidate S beats the population-mean and Ridge baselines on point estimate, and the paired interval against B1 excludes zero while the one against B2 doesn't. HistGradientBoosting (B3) is right there with S, and the structured head's edge over the unstructured Candidate U is small at this sample size. Personalisation helps on point estimate with an interval that includes zero. The conformal bands over-cover at nominal 90% and are wide, which tells me the calibration patients were harder to predict than the test patients — useful to know, not a selling point.

<!-- cgmacros-results:start -->
**First real-data results (2026-12-23).** I trained on 27 CGMacros participants and scored on 6 held-out patients (155 meals, after setting aside each test patient's first 5 meals for personalisation). MAE below is the mean of per-patient means over 0-120 min, with patient-level bootstrap 95% intervals. Full tables, per-group numbers, degradation scenarios, and provenance are in [reports/](reports/) and `reports/results_cgmacros.json`, generated by `python scripts/evaluate_cgmacros.py`.

| Model | MAE 0-120 mg/dL [95% CI] |
|---|---|
| B0 persistence | 33.16 [22.01, 42.08] |
| B1 population mean | 27.87 [22.86, 32.87] |
| B2 Ridge | 25.27 [18.95, 30.98] |
| B3 HistGradientBoosting | 24.12 [17.31, 30.22] |
| Candidate U (unstructured head, 3-seed mean) | 24.56 [17.50, 30.41] |
| Candidate S (dual-gamma head, 3-seed mean) | 24.26 [16.93, 30.40] |
| Adapted S (K=5 personalisation) | 23.55 [16.71, 29.26] |

Candidate S met the criterion I set before running (beat B1 and B2 on point estimate): S - B1 = -3.60 mg/dL [-6.39, -1.19], S - B2 = -1.01 [-2.69, 0.98]. Personalisation at K=5 changed MAE by -0.71 mg/dL [-2.56, 0.69] versus unadapted S. Nominal 90% conformal intervals, calibrated on 6 separate patients, covered 96.2% of test points at a mean width of 146.1 mg/dL. Six test patients is small: intervals are wide, per-group numbers are descriptive, and none of this is clinical validation.
<!-- cgmacros-results:end -->

## Quick start

Requires Python 3.10–3.12.

```bash
git clone https://github.com/Saumojit30/Aegis.git
cd Aegis
python -m pip install -e ".[dev]"

# Build processed samples from the synthetic demo data (seeds demo patients)
python scripts/run_pipeline.py

# Ingest CGMacros and export the serving bundle (the model my results describe).
# The bundle is gitignored: trained weights stay out of git.
python scripts/ingest_cgmacros.py
python scripts/export_cgmacros_bundle.py

# Start the API, then the dashboard in a second terminal
python scripts/run_demo.py --no-browser        # API: http://localhost:8000/docs
cd services/frontend && npm install && npm run dev   # http://localhost:3000
```

Run the tests:

```bash
pytest tests/ -q
ruff check aegis/ services/ tests/ scripts/
```

Docker (backend on `:8000`, inference service on `:8001`; no frontend container):

```bash
docker compose up --build
```

Note: the backend serves `artifacts/bundle-cgmacros/` when it exists. Without it, the committed synthetic-demo bundle in `artifacts/bundle/` serves instead, and if no bundle loads at all the mock provider answers — never silently: `GET /health` reports the active provider, whether mock fallback is on, and what the served model was trained on, and the dashboard footer shows the same provenance. Set `AEGIS_BUNDLE_DIR` to choose a bundle explicitly; the frontend reads the API address from `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`).

## API sketch

`POST /predict` (full contract in `services/common/contracts.py`):

```json
{
  "patient_id": "P020",
  "t0": "2026-10-14T12:30:00Z",
  "meal": {
    "carbs_g": 65.0,
    "protein_g": 18.0,
    "fat_g": 12.0,
    "fiber_g": 6.0,
    "meal_type": "lunch"
  },
  "g_t0": 122.0,
  "degradation": "D0"
}
```

The response contains the 36-step trajectory (5–180 min), interval band, peak/time-to-peak metrics, reliability label, personalisation status, and the research-prototype disclaimer. `POST /simulate` adds labelled what-if scenarios; patient, telemetry, meal, and replay endpoints are listed in the OpenAPI docs.

## Repository structure

```text
aegis/            Core library: data, features, models, personalisation,
                  uncertainty, degradation, evaluation, training
services/         FastAPI backend, inference service, shared contracts,
                  Next.js dashboard wired to the live API
scripts/          Demo data generation, pipeline, CGMacros ingestion,
                  evaluation, bundle export, demo runner, model audit CLI
configs/          YAML configuration, CGMacros patient splits, uncertainty table
data/demo/        Synthetic demo fixtures (not patient data)
artifacts/bundle/ Committed model bundle trained on the synthetic demo data
                  (the CGMacros serving bundle is exported locally, gitignored)
tests/            Unit and integration tests
docs/             Design blueprint and roadmap (some metrics there are legacy)
reports/          CGMacros audit, generated result tables, results JSON
openspec/         Spec-driven change proposals and archived changes
```

## Limitations

- First real-data evaluation is done, but on 6 test patients from one small single-site cohort; the structured-head advantage over B3/Candidate U is not established at this size.
- The residual head is unconstrained, so forecasts are not strictly physiologically bounded.
- Insulin, walk, and food-sequencing effects are literature-style assumptions, not learned or validated.
- No authentication or rate limiting on the API; CORS is permissive. Research/demo use only.
- CGMacros is a small, single-site cohort; even after the real-data rebuild, generalisation beyond it would need external validation.

## Roadmap

1. ~~Real CGMacros ingestion~~ Done Dec 2026 — see the audit report.
2. ~~Honest evaluation per the protocol above~~ Done Dec 2026 — first results above; next is a larger/repeated evaluation design before drawing conclusions.
3. ~~Wire the dashboard to live inference~~ Done Dec 2026 — live `/predict`/`/simulate`, honest unreachable state, duplicate static UI retired. Next: pick an API host so the public page shows live curves too.
4. Auth, rate limits, and a measured latency benchmark before any deployment claim.

## References

- CGMacros dataset, PhysioNet. DOI: [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658) (CC BY-NC-SA 4.0). Dataset paper: *Scientific Data* 2025, 12:1557. DOI: [10.1038/s41597-025-05851-7](https://doi.org/10.1038/s41597-025-05851-7).
- Angelopoulos, A. N., & Bates, S. (2023). Conformal prediction: A gentle introduction. *Foundations and Trends in Machine Learning*, 16(4), 494–591.
- American Diabetes Association. (2024). *Standards of Care in Diabetes—2024*. Diabetes Care, 47(Suppl. 1).

## License

Code: [Apache-2.0](LICENSE). Demo data fixtures are synthetic; CGMacros-derived material, where applicable, remains under [CC BY-NC-SA 4.0](LICENSE-DATA) with attribution in [ATTRIBUTION.md](ATTRIBUTION.md).
