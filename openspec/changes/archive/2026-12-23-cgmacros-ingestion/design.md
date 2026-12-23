# Design Notes: CGMacros Ingestion

## Flow

```
PhysioNet zip + SHA256SUMS.txt
  -> verify checksum, extract to data/raw/cgmacros/     (gitignored)
  -> find participant CSVs + bio.csv
  -> harmonise header variants to canonical schema
  -> data/processed/cgmacros/P###.csv + patients.csv    (gitignored)
  -> audit summary -> reports/cgmacros_audit.md         (aggregates only)
  -> isolated-meal samples -> data/processed/samples_cgmacros.json
```

## Canonical schema (one row per minute, per participant)

| Column | Comes from | Notes |
|---|---|---|
| timestamp | Timestamp | date-shifted; I only use relative time |
| dexcom_gl | Dexcom GL | my primary CGM, mg/dL |
| libre_gl | Libre GL | kept separate, never averaged with Dexcom |
| hr | HR | bpm; missing for some participants |
| activity_mets | METs / 10 | source stores METs x10 |
| activity_intensity | Intensity | ordinal 0-3 where METs isn't available |
| meal_type, calories, carbs, protein, fat, fiber | meal columns | filled only on meal rows |
| amount_consumed | Amount Consumed | checking coverage in the audit first |
| image_path | Image path | recorded for later; not used yet |

I select columns by name through a variant map. If a required column is
missing or unknown, ingestion raises instead of guessing by position — one
real file swaps the Dexcom/Libre order, and a fixture test covers that.

## Rules I'm following

- **Raw data stays out of git.** `data/raw/` and `data/processed/` are
  gitignored; the audit report holds aggregates only.
- **Filled CGM minutes aren't measurements.** Dexcom (5-min) and Libre
  (15-min) values are filled to 1-minute rows in the source, so my 5-min
  resampling and masks treat them accordingly.
- **Isolated meals only.** No other meal within the 180-minute window, at
  least 80% Dexcom coverage in the hour before and across the window, and
  carbs present. I'll report counts at 70/80/90% thresholds in the audit so
  I can pick the threshold with evidence.
- **Group labels** from HbA1c bands in `bio.csv` (healthy <5.7,
  prediabetes 5.7-6.4, type 2 diabetes >=6.5), checked against any released
  group column; mismatches get listed in the audit.
- **Provenance in the audit header** — zip checksum, download date, and the
  commit that generated it, so later results trace back to this snapshot.

## Edge cases

- Bad checksum or truncated download: stop, extract nothing.
- Bio row without a folder (or the reverse): counted in the audit and left
  out of samples.
- Duplicate or non-monotonic timestamps, glucose outside 20-600 mg/dL:
  counted in the audit and masked downstream rather than silently dropped;
  exact duplicates are deduplicated and counted.
