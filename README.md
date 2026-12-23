# Aegis

**A research prototype for forecasting the 180-minute glucose curve after a meal — built to test whether physiological structure, few-shot personalisation, and calibrated uncertainty help when clinical data is scarce.**

[![CI](https://github.com/Saumojit30/Aegis/actions/workflows/ci.yml/badge.svg)](https://github.com/Saumojit30/Aegis/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

> [!WARNING]
> **Status: prototype, not validated, not a medical device.**
> Aegis currently runs on a small **synthetic demo dataset** (see [Data](#data)). It has **not** been evaluated on real patient data, so this README reports **no accuracy, coverage, or latency numbers** — earlier versions quoted metrics that came from the synthetic demo and have been withdrawn (see [Evaluation status](#evaluation-status)). Nothing here is medical advice or suitable for treatment decisions, and the insulin simulation is an unvalidated modelling assumption, not a dosing tool.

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
| Feature pipeline (5-min grid, missingness masks, meal/static/anchor features) | Implemented; exercised on synthetic demo data |
| Candidate S structured forecaster + Candidate U unstructured baseline | Implemented in PyTorch (`aegis/models/`) |
| Baselines B0–B4 (persistence, population mean, Ridge, HistGBDT, patient mean) | Implemented (`aegis/models/baselines.py`) |
| Few-shot personalisation (PCA basis, Ridge, similarity prior) | Implemented (`aegis/personalisation/`) |
| Conformal interval machinery + degradation scenarios D0–D7 | Implemented (`aegis/uncertainty/`, `aegis/degradation/`); **calibration not yet validated on real held-out patients** |
| Insulin pharmacokinetics (bolus/basal, IOB) | Assumption-driven simulation only; **no insulin data in training, not validated** |
| FastAPI backend + inference service, typed contracts, replay over WebSocket, SQLite/Postgres models | Implemented (`services/`); no authentication yet — do not expose publicly with real data |
| Dashboard (Next.js + static page) | **Illustrative demo UI**: the displayed trajectory is a fixed example curve and what-if is computed in the browser; it is not yet wired to live model inference |
| Tests | 101 test functions across 18 modules; CI runs ruff + pytest on Python 3.11/3.12 |
| Real-data training/evaluation | **Not done yet** — see roadmap |

## Data

- **Demo data (`data/demo/`) is fully synthetic.** `scripts/build_demo_data.py` invents 6 patients (2 healthy, 2 prediabetes, 2 type 2 diabetes), 3 fixed meals per day for 3 days (54 meals), and generates glucose responses from a gamma curve. It exists so the pipeline, API, and tests run offline. Any metric computed on it measures recovery of the generator, not clinical performance.
- **Intended real dataset: CGMacros** (PhysioNet, DOI [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658)) — 45 participants (15 healthy, 16 prediabetes, 14 type 2 diabetes) over ~10 days with dual CGM, activity, and logged meal macronutrients, under CC BY-NC-SA 4.0. I've now ingested it locally: `scripts/ingest_cgmacros.py` downloads the archive, verifies it against the published SHA256SUMS, harmonises the released file layout, and builds isolated-meal samples (1,260 at 80% Dexcom coverage) under `data/processed/`. The audit in [reports/cgmacros_audit.md](reports/cgmacros_audit.md) reconciles the cohort and meal counts against the dataset paper. No CGMacros records are committed to this repo; training and evaluation on this data are the next step.
- **Synthetic EHR layer** (`aegis/data/ehr_synthetic.py`) generates deterministic, explicitly flagged (`is_synthetic: true`) clinical records to exercise the multimodal plumbing. It is not patient data.
- **Meal presets** in the backend are source-labelled (IFCT 2017 / USDA) example values that have not been independently re-verified against those tables.

See [ATTRIBUTION.md](ATTRIBUTION.md) for provenance and licensing.

## Evaluation status

**There are no validated performance numbers for Aegis yet.** A previous version of this README reported MAE, personalisation gains, conformal coverage, Clarke error-grid scores, and sub-15 ms latency. An audit (Dec 2026) found those figures were computed on the 54 synthetic demo meals, that some baseline rows in the reports were hardcoded rather than computed in the same run, that the nominal 5-fold split collapsed to 2 non-empty folds, and that conformal coverage was measured on the same residuals used to fit the quantiles. The numbers were therefore withdrawn rather than restated. The old report tables, slide metrics, and status claims were removed in the same cleanup; `reports/` now contains withdrawal notices until real results exist.

The planned real-data protocol, before any number returns to this README:

- Train/validate/calibrate/test split **by patient**, stratified by glycaemic group, with calibration patients disjoint from test patients.
- Isolated meals only (no neighbouring meal inside the 180-min window); adaptation meals excluded from personalisation scoring.
- All baselines computed in the same run; README numbers generated from a single results file tied to a logged run.
- Conformal quantiles fitted on calibration patients only; coverage **and interval width** reported on test patients.
- Degradation scenarios recalibrated on calibration data only; early stopping on validation patients, never test.

## Quick start

Requires Python 3.10–3.12.

```bash
git clone https://github.com/Saumojit30/Aegis.git
cd Aegis
python -m pip install -e ".[dev]"

# Build processed samples from the synthetic demo data
python scripts/run_pipeline.py

# Run the demo server (API + illustrative dashboard)
python scripts/run_demo.py --no-browser
# Dashboard: http://localhost:8080/dashboard   API docs: http://localhost:8080/docs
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

Note: if the model bundle in `artifacts/bundle/` is missing, the backend falls back to a mock inference provider; `GET /health` reports which provider is active. The bundled model was trained on the synthetic demo data.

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
                  Next.js dashboard (illustrative), static dashboard page
scripts/          Demo data generation, pipeline, demo runner, model audit CLI
configs/          YAML configuration and the current uncertainty table
data/demo/        Synthetic demo fixtures (not patient data)
artifacts/bundle/ Model bundle trained on the synthetic demo data
tests/            Unit and integration tests
docs/             Design blueprint and roadmap (some metrics there are legacy)
reports/          Legacy synthetic-demo outputs — do not cite
openspec/         Spec-driven change proposals and archived changes
```

## Limitations

- No real-data validation yet; the structured-head hypothesis is untested where it matters.
- The residual head is unconstrained, so forecasts are not strictly physiologically bounded.
- Insulin, walk, and food-sequencing effects are literature-style assumptions, not learned or validated.
- No authentication or rate limiting on the API; CORS is permissive. Research/demo use only.
- CGMacros is a small, single-site cohort; even after the real-data rebuild, generalisation beyond it would need external validation.

## Roadmap

1. ~~Real CGMacros ingestion~~ Done Dec 2026 — see the audit report.
2. Honest evaluation per the protocol above; publish whatever the numbers are, including if a baseline wins.
3. Wire the dashboard to live inference; remove the duplicate static UI; label every displayed curve with its source.
4. Auth, rate limits, and a measured latency benchmark before any deployment claim.

## References

- CGMacros dataset, PhysioNet. DOI: [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658) (CC BY-NC-SA 4.0). Dataset paper: *Scientific Data* 2025, 12:1557. DOI: [10.1038/s41597-025-05851-7](https://doi.org/10.1038/s41597-025-05851-7).
- Angelopoulos, A. N., & Bates, S. (2023). Conformal prediction: A gentle introduction. *Foundations and Trends in Machine Learning*, 16(4), 494–591.
- American Diabetes Association. (2024). *Standards of Care in Diabetes—2024*. Diabetes Care, 47(Suppl. 1).

## License

Code: [Apache-2.0](LICENSE). Demo data fixtures are synthetic; CGMacros-derived material, where applicable, remains under [CC BY-NC-SA 4.0](LICENSE-DATA) with attribution in [ATTRIBUTION.md](ATTRIBUTION.md).
