# Tasks: CGMacros Real-Data Ingestion

## 1. Download
- [ ] 1.1 `download_cgmacros()` fetches zip + SHA256SUMS.txt (PhysioNet HTTPS, S3 optional), verifies sha256, extracts to `data/raw/cgmacros/`
- [ ] 1.2 Idempotent: verified existing download is reused; corrupt/partial is re-fetched
- [ ] 1.3 CLI entry point with clear progress and failure messages

## 2. Harmonisation
- [ ] 2.1 Layout discovery: participant CSVs + bio.csv wherever the zip puts them
- [ ] 2.2 Header-variant map -> canonical schema, name-based column selection
- [ ] 2.3 METs x10 normalisation; Intensity kept as its own column with flag
- [ ] 2.4 Emit normalised per-participant CSVs + patients.csv (gitignored)

## 3. Audit
- [ ] 3.1 Aggregate audit: groups, rows, per-signal completeness, meal counts, macro distributions
- [ ] 3.2 Reconcile against dataset paper (45 participants, ~1,706 meals); explain discrepancies
- [ ] 3.3 Isolated-meal counts per group at 70/80/90% coverage thresholds
- [ ] 3.4 Write `reports/cgmacros_audit.md` with provenance header (zip sha256, date, commit)

## 4. Samples
- [ ] 4.1 Isolated-meal sample builder in existing sample format
- [ ] 4.2 No future information in features; adaptation meals remain identifiable for later exclusion from scoring

## 5. Tests & verification
- [ ] 5.1 Mini fixture: 2 fake participants, one header variant, one Intensity-only, one swapped CGM order
- [ ] 5.2 Unit tests: checksum failure aborts, variant mapping, METs scaling, isolated-meal rule
- [ ] 5.3 Full real run once locally; audit numbers checked by hand against source files
- [ ] 5.4 Ruff clean, CI green, no raw data in git status
