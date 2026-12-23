# Aegis: Slide Deck Outline

Research prototype — no validated performance numbers yet. Do not add
metrics to these slides until the real-data evaluation in the README has
run and the numbers trace to a logged run.

## Slide 1: Title
- Aegis: forecasting the 180-minute glucose curve after a meal.
- Disclaimer: research prototype on synthetic demo data; not a medical
  device, not medical advice.

## Slide 2: Problem
- Postprandial excursions vary hugely between people eating the same meal.
- Clinical cohorts are small, sensors drop out, and unconstrained neural
  networks overfit into physiologically implausible curves.

## Slide 3: Idea
- Constrain the output to dual-gamma absorption kinetics (fast pool +
  fat-delayed slow pool) instead of 36 free predictions.
- Personalise with a low-rank residual correction (PCA basis + Ridge,
  similarity prior for cold start) instead of per-patient retraining.
- Report conformal-style intervals with a reliability label that
  degrades under sensor loss.

## Slide 4: System
- Feature pipeline with missingness masks -> GRU fusion encoder ->
  structured head -> personalisation -> intervals -> FastAPI service.
- What-if modifiers labelled model-driven vs assumption-driven.

## Slide 5: Data status (be explicit)
- Current demo data is fully synthetic: 6 invented patients, 54 meals.
- Intended real dataset: CGMacros (PhysioNet), 45 participants
  (15 healthy / 16 prediabetes / 14 type 2 diabetes), CC BY-NC-SA 4.0.
- Real-data ingestion and evaluation are the next milestone; earlier
  synthetic-demo metrics were withdrawn.

## Slide 6: Evaluation plan
- Patient-level train/validate/calibrate/test splits, stratified by
  glycaemic group; calibration patients disjoint from test patients.
- Isolated meals only; adaptation meals excluded from scoring.
- Baselines computed in the same run; coverage reported with width.
- Success criterion decided before running: beat population-mean and
  Ridge baselines on held-out patients, or report that it does not.

## Slide 7: Limitations
- No real-data validation yet; insulin/walk/sequencing are assumptions.
- Dashboard is illustrative, not live inference. No API auth yet.
- Small single-site cohort even after CGMacros ingestion.

## Slide 8: Roadmap
1. CGMacros ingestion + honest evaluation.
2. Dashboard wired to live inference.
3. Auth/rate limits, measured latency, external validation if possible.
