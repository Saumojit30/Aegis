# Tasks: CGMacros Ingestion

## Download
- [ ] Fetch zip + SHA256SUMS.txt from PhysioNet (S3 optional), verify sha256, extract to `data/raw/cgmacros/`
- [ ] Reuse a verified download; re-fetch if corrupt or partial
- [ ] CLI with clear progress and failure messages

## Harmonisation
- [ ] Discover participant CSVs and bio.csv in the extracted layout
- [ ] Map header variants to the canonical schema by column name
- [ ] Normalise METs x10; keep Intensity as its own flagged column
- [ ] Write normalised per-participant CSVs and patients.csv (gitignored)

## Audit
- [ ] Participants per group, rows, per-signal completeness, meal counts, macro distributions
- [ ] Reconcile with the dataset paper (45 participants, ~1,706 meals); explain differences
- [ ] Isolated-meal counts per group at 70/80/90% coverage thresholds
- [ ] Write `reports/cgmacros_audit.md` with provenance header

## Samples
- [ ] Build isolated-meal samples in the existing sample format
- [ ] Features use nothing after prediction time; adaptation meals stay identifiable so scoring can exclude them later

## Tests
- [ ] Mini fixture: header variant, Intensity-only participant, swapped CGM order
- [ ] Tests for checksum failure, variant mapping, METs scaling, isolated-meal rule
- [ ] One full real run; spot-check audit numbers against source files
- [ ] Ruff clean, CI green, no raw data in git
