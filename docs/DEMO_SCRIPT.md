# Aegis Demo Walk-Through

Keep this honest: the demo runs on synthetic data and the dashboard curve
is an illustrative fixed example, not live model output. Say so on camera.

## Setup
```bash
python -m pip install -e ".[dev]"
python scripts/run_pipeline.py   # synthetic demo samples
python scripts/run_demo.py --no-browser
# http://localhost:8080/dashboard   http://localhost:8080/docs
```

## Script
1. **Framing (30s).** "Aegis is a research prototype for forecasting the
   180-minute glucose curve after a meal. It is not a medical device.
   Everything you will see runs on synthetic demo data; real-data
   validation on CGMacros is the next milestone."
2. **Idea (60s).** Small cohorts make unconstrained networks overfit, so
   the model head is constrained to dual-gamma absorption kinetics, with
   few-shot personalisation via a low-rank residual correction and
   conformal-style intervals plus a reliability label.
3. **API (60s).** Show `POST /predict` in the OpenAPI docs: meal macros
   in, 36-step trajectory with interval band and reliability label out.
   Point out the disclaimer in every response and the model-driven vs
   assumption-driven labels in `POST /simulate`.
4. **Dashboard (30s).** "This dashboard is an illustrative UI with a
   fixed example curve; wiring it to live inference is pending." Show
   the what-if controls as a UX prototype only.
5. **Status (30s).** No performance numbers are claimed yet; earlier
   synthetic-demo metrics were withdrawn. Next step is the patient-level
   CGMacros evaluation described in the README.
