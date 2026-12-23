# data-ingestion Specification

## Purpose
How I bring the real CGMacros dataset into Aegis: verified download, schema
harmonisation across the released file variants, an aggregate audit, and
isolated-meal sample building for training and evaluation.

## Requirements

### Requirement: Verified Download
The archive and its SHA256SUMS.txt MUST be downloaded and the checksum
verified before extraction. A mismatch MUST abort ingestion with no partial
state. Raw data MUST stay outside version control.

#### Scenario: Checksum mismatch
- **WHEN** the archive does not match SHA256SUMS.txt
- **THEN** ingestion stops with an error and extracts nothing.

### Requirement: Schema Harmonisation
Participant files MUST map to the canonical schema by column name across all
header variants. METs MUST be normalised from x10 storage. Dexcom and Libre
MUST remain separate columns.

#### Scenario: Swapped CGM column order
- **WHEN** a file lists Libre before Dexcom
- **THEN** values still land in the correct canonical columns.

#### Scenario: Intensity-only activity
- **WHEN** a participant has ordinal Intensity instead of METs
- **THEN** output carries activity_intensity with an explicit flag.

### Requirement: Data Audit
Ingestion MUST produce an aggregate-only audit with provenance (archive
checksum, date, commit), counts reconciled against the dataset paper,
per-signal completeness, and isolated-meal counts per glycaemic group.

#### Scenario: Count discrepancy
- **WHEN** ingested counts differ from the published cohort numbers
- **THEN** the audit states the difference and its cause.

### Requirement: Isolated-Meal Samples
A meal enters samples only if no other meal occurs within the 180-minute
window, CGM coverage meets the stated thresholds, and carbs are present.
Features MUST NOT use information after prediction time.

#### Scenario: Overlapping meals
- **WHEN** a second meal is logged 90 minutes after the first
- **THEN** the first meal is excluded and counted in the audit exclusions.
