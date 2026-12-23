# OpenSpec Change Proposal: CGMacros Real-Data Ingestion

**Change Name:** `cgmacros-ingestion`
**Status:** PROPOSED — awaiting approval
**Date:** 2026-12-23
**Capability:** `data-ingestion` (new), touches `data-pipeline`

## Why

Aegis has never seen real patient data. `aegis/data/download.py` only logs
the download command, and every number the project ever published came from
54 synthetic demo meals (withdrawn Dec 2026). The model architecture cannot
be judged — by us or by an interviewer — until it trains and evaluates on
the real CGMacros cohort. This change is step 1 of the rebuild: get the real
data in, verified and harmonised, with an honest audit of what is actually
usable. No training, no metrics, no claims in this change.

## What the real dataset looks like

CGMacros v1.0.0 (PhysioNet, DOI 10.13026/3z8q-x658, CC BY-NC-SA 4.0):
45 participants (15 healthy / 16 prediabetes / 14 type 2 diabetes), ~10 days
each, ~1,706 logged meals. Distribution is a single 657 MB zip
(`CGMacros_dateshifted365.zip`) plus data dictionaries and `SHA256SUMS.txt`.
Inside: one CSV per participant (one row per minute: Timestamp, Libre GL,
Dexcom GL, HR, Calories (Activity), METs, Meal Type, Calories, Carbs,
Protein, Fat, Fiber, Amount Consumed, Image path) and a cohort `bio.csv`.

Known messiness the ingestion must handle (from the dataset paper and
independent audits):
- Per-person files come in multiple header variants; columns must be
  selected by name, never by position. At least one file swaps Dexcom/Libre
  column order.
- Activity is `METs` (stored x10) for most participants, an ordinal
  `Intensity` level (0-3) for ~11, and `Steps` for one.
- Dexcom is 5-min sampling filled to 1-min; Libre is 15-min filled to 1-min.
  Filled values are not independent measurements.
- HR/activity missing for some participants; meal macros present only on
  meal rows; some participant IDs in supplementary tables have no CGM folder.
- Timestamps are date-shifted (privacy); only relative time is meaningful.

## Proposed changes

1. **Real download** — `download_cgmacros()` actually fetches the zip and
   `SHA256SUMS.txt` from PhysioNet (or S3), verifies the checksum before
   extraction, and fails loudly on mismatch. Raw data stays in
   `data/raw/` (gitignored); nothing raw is ever committed.
2. **Layout discovery + harmonisation** — walk the extracted layout, map
   each header variant onto one canonical schema (timestamp, dexcom_gl,
   libre_gl, hr, activity_mets or activity_intensity, meal fields), normalise
   METs x10, and emit one normalised CSV per participant plus a cleaned
   `bio.csv` via the existing `parse_patient_profiles`.
3. **Data audit report** — generated `reports/cgmacros_audit.md` (aggregate
   statistics only, no per-participant rows): participants per group, rows
   and completeness per signal, meal counts, macro distributions, and how
   many meals survive the isolated-meal rule below. Every number computed
   from the downloaded files in that run.
4. **Isolated-meal sample builder (data only)** — extend sample building to
   real meals: a meal is usable only if no other meal occurs within the
   180-min forecast window, pre-meal CGM coverage and post-meal target
   coverage meet stated thresholds, and macros are present. Output is a
   samples file in the existing format so later changes train unchanged.
5. **Tests** — a tiny synthetic fixture mimicking the real layout (including
   a header variant and an Intensity-only participant) so CI tests ingestion
   without the 657 MB download.

## Decisions needed from the user (recommendations given)

- **Primary CGM:** Dexcom (5-min, closer to the 5-min forecast grid);
  Libre kept as a secondary column, not averaged in. *Recommended.*
- **Intensity-only participants:** map Intensity levels to approximate METs
  with an explicit flag, rather than dropping 11 of 45 participants.
  *Recommended, flagged in audit.*
- **Amount Consumed:** if macros describe the full portion, scale by amount
  consumed where present; audit reports how often it is present before we
  commit. *Decide after audit numbers.*

## Out of scope

- Training, evaluation, conformal calibration, any performance number.
- Meal photos / image models; microbiome and gut-health tables.
- Dashboard wiring, API auth, deployment.
- Committing any raw or per-participant processed data (licence + privacy).

## Acceptance gate

- Checksum-verified download reproduced from a clean `data/raw/`.
- Audit report generated from the real files; participant/group/meal counts
  reconciled against the dataset paper (45 participants, ~1,706 meals) or
  discrepancies explained in the report.
- Isolated-meal count reported per glycaemic group — this number decides
  whether the evaluation design in the next change is viable.
- Fixture tests pass in CI; ruff clean. No metric claims anywhere.
