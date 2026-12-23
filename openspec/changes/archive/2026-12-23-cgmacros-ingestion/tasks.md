# Tasks: CGMacros Ingestion

## Download
- [x] Fetch zip + SHA256SUMS.txt from PhysioNet (S3 optional), verify sha256, extract to `data/raw/cgmacros/`
- [x] Reuse a verified download; re-fetch if corrupt or partial
- [x] CLI with clear progress and failure messages

## Harmonisation
- [x] Discover participant CSVs and bio.csv in the extracted layout
- [x] Map header variants to the canonical schema by column name
- [x] Normalise METs x10; keep Intensity as its own flagged column
- [x] Write normalised per-participant CSVs and patients.csv (gitignored)

## Audit
- [x] Participants per group, rows, per-signal completeness, meal counts, macro distributions
- [x] Reconcile with the dataset paper (45 participants, ~1,706 meals); explain differences
- [x] Isolated-meal counts per group at 70/80/90% coverage thresholds
- [x] Write `reports/cgmacros_audit.md` with provenance header

## Samples
- [x] Build isolated-meal samples in the existing sample format
- [x] Features use nothing after prediction time; adaptation meals stay identifiable so scoring can exclude them later

## Tests
- [x] Mini fixture: header variant, Intensity-only participant, swapped CGM order
- [x] Tests for checksum failure, variant mapping, METs scaling, isolated-meal rule
- [x] One full real run; spot-check audit numbers against source files
- [x] Ruff clean, CI green, no raw data in git
