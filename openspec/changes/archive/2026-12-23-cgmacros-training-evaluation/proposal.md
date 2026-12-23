# Training and Evaluation on CGMacros

Now that ingestion is done, I have 1,260 isolated-meal samples from 45 real
participants (421 healthy, 475 prediabetes, 364 type 2 diabetes). This
change trains my models on that data and evaluates them on patients the
models have never seen. Whatever numbers come out are the numbers I publish
— including if a simple baseline wins.

## How I'm splitting the data

Patient-level, stratified by glycaemic group, fixed seed, written to a
splits file before any training run:

| Split | Patients | Healthy | Prediabetes | T2D | Used for |
|---|---|---|---|---|---|
| Train | 27 | 9 | 10 | 8 | fitting models and baselines |
| Validation | 6 | 2 | 2 | 2 | early stopping, model selection |
| Calibration | 6 | 2 | 2 | 2 | conformal intervals, reliability thresholds |
| Test | 6 | 2 | 2 | 2 | final numbers, touched once |

Calibration patients are disjoint from test patients, so the coverage I
report is honest split-conformal coverage, not in-sample. Test meals are
never used for training, tuning, threshold-picking, or early stopping.

## What I'm comparing

Everything fitted on train patients only, scored on the same test meals,
in the same run:

- **Baselines** B0 persistence, B1 population mean, B2 Ridge, B3
  HistGradientBoosting, B4 patient mean
- **Candidate U** — GRU with a direct 36-step head
- **Candidate S** — GRU with my dual-gamma absorption head
- **Adapted S** — Candidate S plus few-shot personalisation. For each test
  patient the first K meals (chronological) are adaptation only and are
  excluded from scoring; K = 0/1/3/5 reported as a curve.

## What I measure

Primary: MAE over 0-120 min. Also 120-180 MAE, peak error, time-to-peak
error, Clarke Error Grid zones, and conformal coverage with mean interval
width (coverage without width is meaningless). Results reported overall and
per glycaemic group, with patient-level bootstrap confidence intervals —
resampling patients, not meals, because meals from one person aren't
independent. Neural models run with 3 seeds; I report mean and spread
instead of picking the best seed.

## Decisions I'm locking in before running

- **Success criterion, stated now:** Candidate S beats B1 and B2 on test
  MAE 0-120 as a point estimate, with the paired patient-bootstrap interval
  reported alongside. With only 6 test patients the interval will be wide;
  if it includes zero I say so. If S loses, the README says that.
- **Macro outliers:** meals with implausible logged macros (from the audit:
  carbs up to 761 g) are excluded by explicit bounds written in code and
  counted in the report — no silent clipping.
- **Amount Consumed:** units are mixed in the source, so macros stay as
  logged for this run; harmonising it is a later experiment, not a silent
  preprocessing choice.
- **Intensity-only participants** stay in, with the flagged approximate
  activity mapping from ingestion.
- **Degradation scenarios D0-D7** run on test patients with intervals
  recalibrated on calibration patients only.

## Reporting

One results JSON from the run is the single source; report tables and any
README numbers are generated from it, with the data checksum, splits file,
seeds, and commit recorded. If a number isn't in that file, it doesn't go
in the README.

## Not in this change

Dashboard wiring, API auth, deployment, meal-photo models, and any
hyperparameter search beyond early stopping on validation. Tuning against
test is how projects fool themselves; I'm not doing it.

## How I'll know it's done

- Splits file committed before training; test set touched once.
- One command reproduces the full comparison and writes the results JSON.
- Reports regenerated from that JSON; README updated with the real numbers
  and their intervals, whatever they are.
- CI green; no per-participant data committed.
