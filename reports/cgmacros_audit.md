# CGMacros audit — what I'm working with

Generated 2026-12-23 from the checksum-verified download (archive sha256 `05c8b0e6f1a2757050aced55ce4bf6ab2ac9b30f2fd8ca193056812d9c621d4d`), code at commit `eff6dc4`. Aggregates only; per-participant data stays in `data/processed/`.

## Cohort

I have **45 participants** with CGM files and **45 rows** in `bio.csv`: healthy 15, prediabetes 16, t2d 14 by HbA1c group. The dataset paper describes 45 participants (15 healthy, 16 prediabetes, 14 type 2 diabetes), so this matches.

- Bio rows without a CGM file: none
- CGM files without a bio row: none
- Total minute rows across participants: 687,580
- Distinct header variants in participant files: 9
- Activity source per participant: mets 34, intensity 11
- Invalid timestamps dropped: 0; duplicate timestamps deduplicated: 0; Dexcom values outside 20–600 mg/dL masked: 0

## Signal completeness (share of minute rows present)

| Signal | Present |
|---|---|
| dexcom_gl | 91.6% |
| libre_gl | 100.0% |
| hr | 88.8% |
| activity_mets | 72.9% |
| activity_intensity | 22.8% |

Dexcom is my primary CGM. Its 5-minute sampling is filled to 1-minute rows in the source, so completeness here counts filled rows too — meal coverage below is computed on the 5-minute grid instead.

## Meals

I count **1706 logged meals** (paper: ~1,706): healthy 634, prediabetes 617, t2d 455.

| Macro (as logged) | Meals with value | Median | IQR | Max |
|---|---|---|---|---|
| calories | 1706 | 448 | 268–712 | 2826 |
| carbs_g | 1706 | 50 | 24–73 | 761 |
| protein_g | 1706 | 22 | 10–44 | 148 |
| fat_g | 1706 | 14 | 10–30 | 508 |
| fiber_g | 1705 | 4 | 0–7 | 2830 |

Amount Consumed is recorded for 1642 of 1706 meals (96.2%), but the units are mixed: 1120 meals say 100, 208 say a fraction at or below 1, 131 say more than 100 (up to 900), and 39 say 0. Before I scale any macros by it, I need to harmonise those conventions — for now samples carry the raw value and macros stay as logged. A few macro values are also implausible as logged (carbs up to 761 g), which the training change should handle with explicit outlier rules rather than silent clipping.

## Isolated meals I can forecast from

A meal counts here when no other meal falls inside its 180-minute window, raw Dexcom coverage on the 5-minute grid meets the threshold both in the hour before and across the window, and carbs are logged.

| Coverage threshold | Total | Healthy | Prediabetes | Type 2 diabetes |
|---|---|---|---|---|
| 70% | 1271 | 422 | 481 | 368 |
| 80% | 1260 | 421 | 475 | 364 |
| 90% | 1256 | 420 | 473 | 363 |

At the 80% threshold I built **1260 samples** into `data/processed/samples_cgmacros.json` in my existing sample format. That per-group count is what shapes the evaluation design next: patient-level splits have to leave enough meals in every group.
