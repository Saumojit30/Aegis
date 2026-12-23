# CGMacros Ingestion

I'm bringing the real CGMacros dataset into Aegis. So far the pipeline has
run on the small synthetic demo set in `data/demo/`, which was enough to
build and test the architecture end to end. Now I want the same pipeline
running on real patients, so the next steps — training, evaluation,
personalisation — measure something real.

## The dataset

CGMacros v1.0.0 (PhysioNet, DOI 10.13026/3z8q-x658, CC BY-NC-SA 4.0):
45 participants (15 healthy, 16 prediabetes, 14 type 2 diabetes), about
10 days each, roughly 1,706 logged meals with macronutrients and photos.
It ships as one 657 MB zip with a `SHA256SUMS.txt`, one CSV per participant
(one row per minute: both CGMs, heart rate, activity, and meal columns
filled on meal rows), plus a cohort `bio.csv` with demographics and labs.

Things I need to handle carefully in the real files:

- Header variants across participant files, including one with the two CGM
  columns in swapped order — so I select columns by name, never by position.
- Activity comes as METs (stored x10) for most participants, an ordinal
  Intensity level for about 11, and Steps for one.
- Dexcom samples every 5 minutes and Libre every 15, both filled to
  1-minute rows. Filled minutes aren't independent measurements, and my
  resampling/masking needs to respect that.
- Timestamps are date-shifted for privacy, so only relative time matters.
- Some supplementary tables list IDs with no CGM folder, and vice versa.

## What I'm building in this change

1. **Download** — fetch the zip and checksums from PhysioNet, verify the
   sha256 before extracting, and fail loudly on mismatch. Raw data lives in
   `data/raw/` and stays out of git.
2. **Harmonisation** — walk the extracted layout and map every header
   variant onto one canonical schema, normalise METs, and write one clean
   CSV per participant plus a cleaned patients table.
3. **Audit** — I want to see what I actually have before training anything:
   participants per group, completeness per signal, meal counts, macro
   distributions, and how many meals are usable for forecasting. This goes
   in `reports/cgmacros_audit.md` as aggregates only.
4. **Meal samples** — a meal becomes a training/evaluation sample only if
   it's isolated (no other meal inside the 180-minute forecast window),
   CGM coverage before and after is good enough, and macros are present.
   Output matches my existing sample format so the model code doesn't change.
5. **Tests** — a tiny fixture that mimics the real layout, including a
   header variant and an Intensity-only participant, so CI covers ingestion
   without downloading 657 MB.

## Choices I'm making

- **Dexcom as the primary CGM** — its 5-minute sampling matches my forecast
  grid. Libre stays as a separate column; I won't average the two.
- **Keeping Intensity-only participants** — dropping 11 of 45 people loses
  too much of a small cohort. I'll flag them and map intensity approximately.
- **Amount Consumed** — I'll check in the audit how often it's recorded
  before deciding whether to scale macros by it.

## Not in this change

Training, evaluation, and any performance numbers come next, once I can see
the audit. Meal photos, microbiome, and gut-health tables are out for now.
No raw or per-participant data gets committed.

## How I'll know it's done

- A clean download verifies against the published checksum.
- The audit reconciles with the dataset paper (45 participants, ~1,706
  meals), or explains any difference.
- I know the isolated-meal count per glycaemic group — that number shapes
  the evaluation design.
- Fixture tests pass in CI and ruff is clean.
