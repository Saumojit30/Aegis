# data-ingestion Specification

## Purpose
Specifies verified download, schema harmonisation, audit, and isolated-meal
sample building for the real CGMacros dataset, replacing the synthetic demo
data as the project's data source. No performance claims originate here.

## Requirements

### Requirement: Verified Download
The system MUST download the CGMacros archive and its SHA256SUMS.txt, verify
the archive checksum before extraction, and abort without partial state on
mismatch. Raw data MUST remain outside version control.

#### Scenario: Checksum mismatch
- **WHEN** the downloaded archive does not match SHA256SUMS.txt
- **THEN** ingestion MUST stop with an error and MUST NOT extract or process the archive.

### Requirement: Schema Harmonisation
Participant files MUST be mapped to the canonical schema by column name
across all released header variants. METs MUST be normalised from the
source x10 storage. Dexcom and Libre glucose MUST remain separate columns.

#### Scenario: Swapped CGM column order
- **WHEN** a participant file lists Libre before Dexcom
- **THEN** values MUST still land in the correct canonical columns.

#### Scenario: Intensity-only activity
- **WHEN** a participant has ordinal Intensity instead of METs
- **THEN** the canonical output MUST carry activity_intensity with an explicit flag, not fabricated METs.

### Requirement: Data Audit
Ingestion MUST produce an aggregate-only audit report with provenance
(archive checksum, date, code commit), participant/group/meal counts
reconciled against the dataset paper, per-signal completeness, and
isolated-meal counts per glycaemic group.

#### Scenario: Count discrepancy
- **WHEN** ingested counts differ from the published cohort numbers
- **THEN** the audit MUST state the difference and its cause rather than silently reporting either number.

### Requirement: Isolated-Meal Samples
A meal MUST enter the samples file only if no other meal occurs within the
180-minute forecast window, pre-meal and target CGM coverage meet the stated
thresholds, and carbohydrate content is present. Features MUST NOT use
information after prediction time t0.

#### Scenario: Overlapping meals
- **WHEN** a second meal is logged 90 minutes after the first
- **THEN** the first meal MUST be excluded from samples and counted in the audit exclusions.
