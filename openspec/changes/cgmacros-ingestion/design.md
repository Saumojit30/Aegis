# Design: CGMacros Real-Data Ingestion

## Pipeline

```
PhysioNet zip (657 MB) + SHA256SUMS.txt
  -> verify sha256 (fail = stop, delete partial)
  -> extract to data/raw/cgmacros/            (gitignored)
  -> discover participant CSVs + bio.csv
  -> harmonise header variants -> canonical schema
  -> data/processed/cgmacros/P###.csv + patients.csv   (gitignored)
  -> audit -> reports/cgmacros_audit.md       (aggregates only, committed)
  -> isolated-meal samples -> data/processed/samples_cgmacros.json (gitignored)
```

## Canonical schema (per participant, 1-min rows)

| Column | Source | Notes |
|---|---|---|
| timestamp | Timestamp | date-shifted; relative time only |
| dexcom_gl | Dexcom GL | primary CGM, mg/dL |
| libre_gl | Libre GL | secondary, never averaged with Dexcom |
| hr | HR | bpm, may be absent per participant |
| activity_mets | METs / 10 | stored x10 in source |
| activity_intensity | Intensity | ordinal 0-3 where METs absent |
| meal_type, calories, carbs, protein, fat, fiber | meal columns | only on meal rows |
| amount_consumed | Amount Consumed | fraction/percent as released; audit first |
| image_path | Image path | recorded, not used in this change |

Columns are selected by name from a variant map; unknown or missing
required columns raise, they are never guessed by position. One known file
swaps Dexcom/Libre order — name-based selection is the fix, covered by a
fixture test.

## Rules

- **No raw data in git.** `data/raw/` and `data/processed/` stay gitignored;
  the audit report contains aggregates only (CC BY-NC-SA + privacy).
- **Filled CGM values:** Dexcom 5-min and Libre 15-min values are filled to
  1-min in the source. Downstream resampling to the 5-min grid must not
  treat filled minutes as independent observations; masks in the existing
  pipeline carry this.
- **Isolated meal:** no other logged meal in (t0, t0+180min], at least 80%
  Dexcom coverage in the 60 min before t0 and at least 80% target coverage
  over the 180-min window, carbs present and > 0. Thresholds are constants
  in one place, reported in the audit, and sensitivity counts (70/90%) are
  included so the next change can choose with evidence.
- **Group labels** come from `bio.csv` HbA1c bands (healthy <5.7,
  prediabetes 5.7-6.4, T2D >=6.5) reconciled with any released group column;
  mismatches are listed in the audit, not silently resolved.
- **Provenance:** audit header records zip sha256, download date, code
  commit, and row/meal counts, so any later number traces to this snapshot.

## Failure modes handled explicitly

- Checksum mismatch or truncated download: abort, no partial extraction.
- Participant folder without CSV, bio row without folder, folder without
  bio row: counted and named by ID in the audit (IDs are already public in
  the dataset), excluded from samples.
- Duplicate timestamps, non-monotonic time, glucose outside 20-600 mg/dL:
  flagged counts in audit; rows kept with masks, not silently dropped,
  except exact duplicates which are deduplicated and counted.
